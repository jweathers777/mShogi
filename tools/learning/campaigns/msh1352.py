"""Approved Chu Shogi pilot under doc-4, using the shared learned stack."""
import gzip
from concurrent.futures import ThreadPoolExecutor
import json
import resource
import subprocess
import sys
import struct
import time
from pathlib import Path

import numpy as np

from tools.experiments.core import digest, encode
from tools.learning import assets, chu_template, fit as fitting, shards, stack
from tools.learning.campaign import jobs, matches, objects

STORE = assets.BUCKET + '/chu/mshogi.chu.jcsa2019.v1/sources/pilot-1352-v1'
EVIDENCE = 'gs://mshogi-experiments-216675633801/runs/MSH-135.2/pilot-v1'
APPROVAL = 'doc-4, approved 2026-12-13, incremental Chu-only hard cap US$30'


def replay(request):
    command = [stack.ENGINES / 'selfplay', '--chu-replay']
    return [json.loads(line) for line in subprocess.check_output(command, input=encode(request)).splitlines()]


def key_rows(records):
    return [digest(key.tobytes()) for key in shards.keys(records)]


def verify_game(history, records):
    record = history['record']
    first = len(record['events']) - len(history['searches'])
    trace = replay(dict(record=record, first=first))
    if trace[-1]['outcome'] != history['outcome'] or len(trace) != len(history['searches']) + 1:
        raise ValueError('replayed game length or outcome differs')
    expected = []
    for ply, (step, (_, depth, score)) in enumerate(zip(trace[:-1], history['searches'], strict=True)):
        if history['outcome'] is None or depth == 0 or score is None or abs(score) >= 1_000_000 - 2*128 or not step['quiet']:
            continue
        winner = history['outcome'].get('winner')
        side = step['side']
        result = 1 if winner is None else 2 * (['sente', 'gote'][side] == winner)
        expected.append((step['key'], side, ply, score, result))
    actual = list(zip(key_rows(records), records['side'], records['ply'], records['score'], records['result'], strict=True))
    if expected != actual:
        raise ValueError(f"Chu quiet rows or labels differ for game {history['game']}")
    return trace


def reserve(store, cfg, work, index):
    """IDs in the common catalog also identify the opening line in every shard."""
    screen, valid, train = cfg['screen_families'], cfg['validation_families'], cfg['training_families']
    count = screen + valid + train
    data = subprocess.check_output([stack.ENGINES / 'selfplay', '--chu-openings', str(count),
                                    str(cfg['seed'])])
    rows = [json.loads(line) for line in data.splitlines()]
    if len(rows) != count or len({r['family'] for r in rows}) != count:
        raise ValueError('incomplete or overlapping Chu family bank')
    key = 'banks/openings.jsonl'
    assets.put(store, key, data)
    # Reserve the frozen benchmarks and both tactical partitions, including all
    # positions along a nonempty authored opening history.
    protected = set()
    directory = Path(__file__).resolve().parents[2] / 'strength/data'
    for bank, field in [('openings', 'openings'), ('tactics', 'positions'), ('forcing', 'positions')]:
        for row in json.loads((directory / f'chu-{bank}-v1.json').read_text())[field]:
            for step in replay(dict(record=row['record'], first=0)):
                protected.add(step['key'])
    reserved = {r['family'] for r in rows[:screen + valid]}
    if {r['family'] for r in rows} & protected:
        raise ValueError('seeded opening duplicates a frozen benchmark')
    protected_ref = objects.save(store, 'banks/protected.json.gz', sorted(protected | reserved))
    return objects.save(store, 'banks/reservation.json',
                        dict(openings=dict(key=key, sha256=digest(data)), seed=cfg['seed'], protected=protected_ref,
                             screen=[0, screen], validation=[screen, screen + valid],
                             training=[screen + valid, count]))


def generate(store, cfg, work, index):
    first, end = stack.games(cfg, index)
    histories = work / 'histories.jsonl'
    path, summary = stack.play_shard(store, cfg, work, first, end, histories)
    header, records = shards.read(path)
    key = f"datasets/{cfg['dataset']}/games-{first:05d}-{end:05d}"
    protected = set()
    depth = {}
    paths = []
    for line in histories.read_bytes().splitlines():
        history = json.loads(line)
        trace = verify_game(history, records[records['game'] == history['game']])
        for step, (_, d, _) in zip(trace[:-1], history['searches'], strict=True):
            group = f"{step['side']}/{(step['pieces'] - 1) * 8 // chu_template.MAX_PIECES}/{d}"
            depth[group] = depth.get(group, 0) + 1
        if cfg.get('role') == 'validation':
            protected.update(step['key'] for step in trace)
        paths.append(digest(encode([step['key'] for step in trace])))
    parts = {}
    for suffix, raw in [('bin', path.read_bytes()), ('jsonl.gz', gzip.compress(histories.read_bytes(), 3, mtime=0))]:
        parts[suffix] = dict(key=f'{key}.{suffix}', sha256=digest(raw), bytes=len(raw))
        assets.put(store, parts[suffix]['key'], raw)
    if protected:
        parts['protected'] = objects.save(store, key + '.protected.json.gz', sorted(protected))
    return dict(summary=summary, parts=parts, paths=paths, depth_by_side_phase=depth, statistics=shards.statistics(records, [header]),
                cpu=stack.cpu(), peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def speed(store, cfg, work, index):
    result = stack.speed(store, cfg, work, index)
    return dict(result, peak_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


def materialize(store, cfg, work, index):
    """Filter the ordered arm and retain complete games up to the actual-node limit."""
    protected = set()
    for ref in cfg['protected']:
        protected.update(objects.fetch(store, ref))
    retained, raw_count, used, searches, games = 0, 0, 0, 0, 0
    removed, positions, files = 0, set(), []
    target = cfg.get('target_nodes')
    last_delta = None
    for i, ref in enumerate(cfg['parts']):
        raw = store.get(ref['key'])
        if digest(raw) != ref['sha256']:
            raise ValueError('raw shard digest differs')
        local = work / f'part-{i}.bin'
        local.write_bytes(raw)
        header, rows = shards.read(local)
        first, end = header['games']
        keep_games = 0
        for nodes, attempts in header['game_work']:
            if target is not None and used + nodes > target:
                last_delta = used + nodes - target
                break
            used += nodes
            searches += attempts
            keep_games += 1
        if keep_games:
            rows = rows[rows['game'] < first + keep_games]
            raw_count += len(rows)
            keys = key_rows(rows)
            keep = np.array([k not in protected for k in keys], dtype=bool)
            removed += int((~keep).sum())
            positions.update(k for k in keys if k not in protected)
            rows = rows[keep]
            games += keep_games
            retained += len(rows)
            header.update(positions=len(rows), games=[first, first + keep_games],
                          game_work=header['game_work'][:keep_games])
            header['counts'] = dict(searches=sum(w[1] for w in header['game_work']),
                                    nodes=sum(w[0] for w in header['game_work']), positions=len(rows))
            meta = encode(header)
            data = struct.pack('<8sII', shards.MAGIC, shards.VERSION, len(meta)) + meta + rows.tobytes()
            key = f"datasets/{cfg['name']}/part-{i:04d}.bin"
            assets.put(store, key, data)
            files.append(dict(key=key, sha256=digest(data), positions=len(rows), bytes=len(data)))
        if keep_games < end - first:
            break
    if not files or target is not None and used < target and last_delta is None:
        raise ValueError('insufficient generated games for requested work')
    manifest = dict(parts=files, raw_parts=cfg['parts'], protected=cfg['protected'],
                    reservation=cfg['reservation'],image=cfg['image'],actual_nodes=used,
                    searches=searches,games=games,raw_rows=raw_count,retained_rows=retained,
                    distinct_inputs=len(positions),removed=removed,first_excluded_game_excess=last_delta)
    return objects.save(store, f"datasets/{cfg['name']}/manifest.json", manifest)


def fit(store, cfg, work, index):
    name = cfg['name']
    config = dict(cfg['config'])
    for part in ('shards', 'validation_shards'):
        manifest = objects.fetch(store, cfg[part])
        config[part] = []
        for i, ref in enumerate(manifest['parts']):
            data = store.get(ref['key'])
            if digest(data) != ref['sha256']:
                raise ValueError('fit shard digest differs')
            path = work / f'{part}-{i}.bin'
            path.write_bytes(data)
            config[part].append(str(path))
    out = work / 'fit'
    def persist(folder, entry):
        # Each epoch supplies an independently restartable state.
        key = f"checkpoints/{name}/update-{entry['updates']:09}.pt"
        assets.put(store, key, (folder / 'latest.pt').read_bytes())
    report = fitting.fit(config, out, checkpoint=persist)
    final = report['selected']
    if final['updates'] != config['fixed_updates'] or final['examples_seen'] != final['updates'] * config['batch_size']:
        raise ValueError('fixed Chu optimizer exposure differs')
    data = (out / final['model']).read_bytes()
    identity = digest(data)
    cases = stack.native_parity(data, work / 'models', stack.ENGINES / 'mshogi')
    key = f'models/{identity}.nnue'
    assets.put(store, key, data)
    return objects.save(store, f'fits/{name}/fit.json', dict(model=dict(key=key,sha256=identity),
                        report=report, native_parity=cases, shards=cfg['shards'], validation_shards=cfg['validation_shards'],
                        peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


def label_probe(store, cfg, work, index):
    """Sample by game and ply before seeing any deeper search scores."""
    history_raw = store.get(cfg['histories']['key'])
    data = store.get(cfg['shard']['key'])
    if digest(history_raw) != cfg['histories']['sha256'] or digest(data) != cfg['shard']['sha256']:
        raise ValueError('calibration input differs')
    path = work / 'shard.bin'
    path.write_bytes(data)
    _, records = shards.read(path)
    panel = set((int(r['game']),int(r['ply'])) for r in records)
    selected = sorted(panel, key=lambda gp: objects.rank(cfg['seed'], *gp))[:cfg['count']]
    result = []
    for line in gzip.decompress(history_raw).splitlines():
        h = json.loads(line)
        number = h['game']
        start = len(h['record']['events']) - len(h['searches'])
        plies = [p for g, p in selected if g == number]
        if not plies:
            continue
        for step in replay(dict(record=h['record'],first=start + min(plies),
                                probes=[start + p for p in plies],budgets=[2000,8000,32000])):
            if 'labels' in step:
                result.append(dict(game=number,ply=step['event']-start,**step))
    if len(result) != cfg['count']:
        raise ValueError('insufficient quiet calibration positions')
    return objects.save(store, f"calibration/{cfg['job']}-{index:02}.json", result)


def screen(store, cfg, work, index):
    reservation = objects.fetch(store, cfg['reservation'])
    raw = store.get(reservation['openings']['key'])
    if digest(raw) != reservation['openings']['sha256']:
        raise ValueError('Chu opening bank differs')
    bank = [json.loads(line) for line in raw.splitlines()][:reservation['screen'][1]]
    data = store.get(cfg['model']['key'])
    model = digest(data)
    if model != cfg['model']['sha256']:
        raise ValueError('Chu candidate differs')
    (work / f'{model}.nnue').write_bytes(data)
    # One VM handles eight opening pairs. Each physical core plays an entire
    # pair in series, sharing no CPU with the other game.
    cpus = matches.physical_cpus()
    if len(cpus) < 2:
        raise ValueError('Chu screen requires two physical CPU slots')
    first = cfg['first'] + index * 8
    binary = stack.ENGINES / 'chu_learned_match'
    evidence = jobs.gcp.GCSStore(EVIDENCE)
    def slot(slot_index):
        results = []
        prefix = ['taskset', '-c', str(cpus[slot_index]), str(binary)]
        for n in range(first + slot_index, first + 8, 2):
            for swap in (False, True):
                opening = bank[n]
                evaluators = [model, 'mshogi.chu.material-placement.v1']
                request = dict(opening=opening['record'], evaluators=evaluators[::-1] if swap else evaluators,
                               clock=dict(base_ms=60000,increment_ms=600),max_plies=2000,wall_ms=1452000)
                stem = f"screen/{cfg['name']}/{n:03d}/swap-{int(swap)}"
                started = time.monotonic()
                raw = subprocess.check_output(prefix + [str(work)], input=encode(request), timeout=1692)
                subprocess.run(prefix + ['--replay'], input=raw, check=True, timeout=240)
                result = json.loads(raw)
                if result['settings'] != request:
                    raise ValueError('replayed opening, model or clock differs')
                turns = result['turns']
                score = None
                if result['stop'] == 'conclusion':
                    outcome = result['conclusion']
                    winner = outcome.get('winner')
                    score = 0.5 if winner is None else float((winner == 'gote') == swap)
                outcome = dict(family=opening['family'],number=n,swapped=swap,score=score,
                               stop=result['stop'],plies=len(turns),seconds=time.monotonic()-started,
                               depth_by_side_phase={},model=model, report_sha256=digest(raw))
                for t in turns:
                    k = f"{t['side']}/{(t['pieces']-1) * 8 // chu_template.MAX_PIECES}/{t['depth']}"
                    outcome['depth_by_side_phase'][k] = outcome['depth_by_side_phase'].get(k, 0) + 1
                assets.put(evidence, stem + '.json.gz', gzip.compress(raw, 3, mtime=0))
                objects.save(evidence, stem + '.result.json', outcome)
                results.append(outcome)
        return results
    with ThreadPoolExecutor(max_workers=2) as pool:
        return [r for result in pool.map(slot, range(2)) for r in result]


OPERATIONS = dict(reserve=reserve, generate=generate, speed=speed, materialize=materialize,
                  fit=fit, label_probe=label_probe, screen=screen)

if __name__ == '__main__':
    jobs.main(sys.modules[__name__])
