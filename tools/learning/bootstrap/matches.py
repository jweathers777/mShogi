"""Run one native, replayed Chess color game per report on an isolated CPU."""

from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import time

from tools.experiments.core import decode, encode, file_hash
from tools.learning import assets, lifecycle
from . import generation

CLASSICAL = 'mshogi.chess.classical-texel.v2'
ENGINE = '/opt/engines/mshogi'
RUNNER = '/opt/engines/mshogi-match'
INFO = re.compile(r'^info depth (\d+) nodes (\d+) time (\d+)(?: |$)')


def physical_cpus():
    cores = {}
    for cpu in sorted(os.sched_getaffinity(0)):
        topology = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        key = tuple((topology / f).read_text().strip() for f in ('physical_package_id', 'core_id'))
        cores.setdefault(key, cpu)
    return list(cores.values())


def stage_players(store, work, name):
    record = decode(store.get('baseline.json'))
    classical = dict(
        path=ENGINE,
        args=['--game', 'chess', 'uci'],
        options=[dict(name='Hash', value='64'), dict(name='ChessEvaluator', value='classical')],
        model_path=None,
        model_identity=CLASSICAL,
        deterministic=True,
    )
    if file_hash(ENGINE) != record['settings']['binary_sha256']:
        raise ValueError('frozen baseline executable changed')
    if name == 'classical':
        return [classical, classical]
    fit = decode(store.get(f'fits/{name}.json'))['run']
    model = fit['model_id']
    _, data = lifecycle.read_model_export(work, model, fit['export_id'], lifecycle.store())
    folder = work / 'models'
    folder.mkdir(exist_ok=True)
    path = folder / (model + '.nnue')
    path.write_bytes(data)
    candidate = dict(
        classical,
        options=[dict(name='Hash', value='64'), dict(name='ChessEvaluator', value=model)],
        model_identity=model,
        model_path=str(path),
    )
    return [candidate, classical]


def config(label, opening, players, swap, nodes=None):
    if nodes:
        clock = 'untimed'
    else:
        clock = {'increment': dict(initial_ns=[60_000_000_000] * 2, increment_ns=600_000_000)}
    return dict(
        schema_version=1,
        id=label,
        engines=players[::-1] if swap else players,
        openings=[{k: v for k, v in opening.items() if k in ('id', 'fen', 'moves')}],
        paired=False,
        claim_policy='auto_claim',
        time_control=clock,
        work=dict(depth=None, nodes=nodes, movetime_ms=None),
        max_plies=len(opening['moves']) + 500,
        watchdogs=dict(
            handshake_ms=5000, ready_ms=5000, response_ms=400000, write_ms=2000, cleanup_ms=1000
        ),
    )


def inspect(report, expected, swap, nodes):
    (game,) = report['games']
    (summary,) = report['summaries']
    issues = []
    if game['failure'] or game['diagnostic_failures'] or game['transcript']['truncated']:
        issues.append('runner failure or incomplete protocol')
    for child in game['engines']:
        if (
            child['cleanup_failures']
            or child.get('retirement_failure')
            or child['identity_truncated']
        ):
            issues.append('engine lifecycle or identity failure')
    entries = game['transcript']['entries']
    telemetry = []
    for i, identity in enumerate(report['engine_identities']):
        player = expected['engines'][i]
        if (
            identity['executable']['sha256'] != file_hash(player['path'])
            or identity['model_identity'] != player['model_identity']
        ):
            issues.append('engine identity mismatch')
        if (
            player['model_path']
            and (identity['model'] or {}).get('sha256') != player['model_identity']
        ):
            issues.append('model file mismatch')
        lines = [e for e in entries if e['engine'] == i]
        if not any(
            e['text'] == f"info string ChessEvaluator {player['model_identity']}" for e in lines
        ):
            issues.append('missing evaluator acknowledgement')
        commands = [e['text'] for e in lines if e['direction'] == 'command']
        if 'setoption name Hash value 64' not in commands:
            issues.append('missing hash configuration')
        for command in (c for c in commands if c.startswith('go ')):
            words = command.split()[1:]
            if nodes:
                valid = words == ['nodes', str(nodes)]
            else:
                valid = (
                    len(words) == 8
                    and set(words[::2]) == {'wtime', 'btime', 'winc', 'binc'}
                    and all(x.isdecimal() for x in words[1::2])
                )
            if not valid:
                issues.append('wrong search limits')
        telemetry.append(
            [tuple(map(int, m.groups())) for e in lines if (m := INFO.match(e['text']))]
        )
    conclusion = game['conclusion']
    scored = game['stop'] == 'chess_conclusion' and summary['unscored'] == 0 and not issues
    flag = conclusion is not None and (
        'time' in str(conclusion).lower() or 'flag' in str(conclusion).lower()
    )
    score = (summary['wins'][int(swap)] + 0.5 * summary['draws']) if scored else None
    return dict(
        score=score,
        issues=sorted(set(issues)),
        flag_review=flag,
        stop=game['stop'],
        conclusion=conclusion,
        telemetry=telemetry[::-1] if swap else telemetry,
    )


def validated(evidence, key, result):
    if result['issues'] or result['flag_review']:
        review_key = f'{key}/technical-review.json'
        if not evidence.exists(review_key):
            raise ValueError(f'inspect technical or flag evidence at {key}')
        review = decode(evidence.get(review_key))
        if (
            review.get('report_sha256') != result['report_sha256']
            or not review.get('reason')
            or review.get('disposition') not in ('genuine-clock-loss', 'unscored')
        ):
            raise ValueError(f'invalid technical disposition for {key}')
        if review['disposition'] == 'unscored':
            return dict(result, score=None)
        if result['issues'] or not result['flag_review'] or result['score'] is None:
            raise ValueError('only a clean verified clock conclusion can count as a clock loss')
    return result


def game(evidence, key, work, opening, players, swap, cpu, nodes):
    local = work / key
    local.mkdir(parents=True, exist_ok=True)
    report = local / 'report.json'
    conf = local / 'config.json'
    raw_key = f'{key}/report.json.gz'
    result_key = f'{key}/result.json'
    if evidence.exists(result_key):
        return validated(evidence, key, decode(evidence.get(result_key)))
    request = config('bootstrap-' + opening['id'], opening, players, swap, nodes)
    conf.write_bytes(encode(request))
    before = time.monotonic()
    env = dict(os.environ, MSHOGI_MODEL_DIR=str(work / 'models'))
    if evidence.exists(raw_key):
        report.write_bytes(gzip.decompress(evidence.get(raw_key)))
    else:
        if evidence.exists(f'{key}/failure.txt'):
            raise ValueError(f'resolve the failed clocked job at {key} before admitting a replay')
        command = ['taskset', '-c', str(cpu), RUNNER, 'run', str(conf), str(report)]
        try:
            subprocess.run(command, env=env, capture_output=True, check=True, timeout=600)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            assets.put(
                evidence,
                f'{key}/failure.txt',
                str(exc).encode() + b'\n' + (exc.stderr or b'')[-4000:],
            )
            raise
        assets.put(evidence, raw_key, gzip.compress(report.read_bytes(), compresslevel=3, mtime=0))
    subprocess.run([RUNNER, 'replay', str(report)], check=True, capture_output=True, timeout=180)
    data = decode(report.read_bytes())
    result = inspect(data, request, swap, nodes)
    result.update(
        opening=opening['id'],
        family=opening['family'],
        swapped=swap,
        seconds=time.monotonic() - before,
        report_sha256=file_hash(report),
    )
    assets.put(evidence, result_key, encode(result))
    return validated(evidence, key, result)


def run(store, cfg, work, index, evidence):
    cat = generation.load_catalog(store, cfg)
    openings = cat[cfg['partition']]
    cpus = physical_cpus()
    offset = cfg.get('cpu_offset', 0) % len(cpus)
    cpus = cpus[offset:] + cpus[:offset]
    count = cfg['slots']
    if not 1 <= count <= len(cpus):
        raise ValueError('requested clock density exceeds exposed physical cores')
    players = stage_players(store, work, cfg['candidate'])
    formal_plan = None
    if cfg['partition'] == 'qualification':
        from . import formal

        formal_plan = formal.verify_plan(store, cfg)

    def worker(slot):
        rows = []
        observer = (
            formal.Observer(
                evidence, cfg['series'], cfg['candidate'], openings, formal_plan['maximum']
            )
            if formal_plan
            else None
        )
        for i in range(cfg['first'] + (index * count + slot), cfg['end'], cfg['tasks'] * count):
            if observer and observer.advance():
                break
            pair = []
            prefix = f"matches/{cfg['series']}/{cfg['candidate']}/{i:05}"
            for swap in (False, True):
                r = game(
                    evidence,
                    f'{prefix}/{int(swap)}',
                    work,
                    openings[i],
                    players,
                    swap,
                    cpus[slot],
                    cfg.get('nodes'),
                )
                pair.append(r['score'])
            score = None if None in pair else sum(pair) / 2
            result = dict(
                i=i,
                opening=openings[i]['id'],
                family=openings[i]['family'],
                scores=pair,
                pair_score=score,
            )
            assets.put(evidence, f'{prefix}/pair.json', encode(result))
            rows.append(result)
            print(json.dumps(dict(pair=i, series=cfg['series'])), flush=True)
        if observer:
            observer.advance()
        return len(rows)

    with ThreadPoolExecutor(count) as pool:
        completed = sum(pool.map(worker, range(count)))
    return dict(pairs=completed, slots=count, cpus=cpus[:count])
