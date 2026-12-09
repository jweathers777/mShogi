"""Measure C3 search work, clock integrity and fixed tactical errors before development."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import statistics
import subprocess
import time

from tools.experiments.core import decode, encode
from tools.learning import assets
from tools.strength import workflow
from . import catalog, generation, matches


def bench(player, root, cpu, directory, command_limit="nodes 50000"):
    command = ['taskset', '-c', str(cpu), player['path'], *player['args']]
    env = dict(os.environ, MSHOGI_MODEL_DIR=str(directory / 'models'))
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env
    ) as proc:

        def send(s):
            proc.stdin.write(s + '\n')
            proc.stdin.flush()

        def until(prefix):
            lines = []
            while True:
                line = proc.stdout.readline()
                if not line:
                    raise RuntimeError('premature UCI EOF')
                line = line.strip()
                lines.append(line)
                if line.startswith(prefix):
                    return lines

        send('uci')
        until('uciok')
        for o in player['options']:
            send(f"setoption name {o['name']} value {o['value']}")
        send('isready')
        ready = until('readyok')
        if f"info string ChessEvaluator {player['model_identity']}" not in ready:
            raise ValueError('incorrect benchmark evaluator')
        base = 'fen ' + root['fen'] if root.get('fen') else 'startpos'
        moves = ' moves ' + ' '.join(root['moves']) if root.get('moves') else ''
        send('position ' + base + moves)
        start = time.monotonic()
        send('go ' + command_limit)
        info = until('bestmove')
        elapsed = time.monotonic() - start
        send('quit')
        proc.wait(timeout=5)
        depth, nodes, ms = next(
            tuple(map(int, m.groups()))
            for line in reversed(info)
            if (m := matches.INFO.match(line))
        )
        return dict(
            id=root['id'],
            depth=depth,
            nodes=nodes,
            engine_ms=ms,
            wall=elapsed,
            nps=nodes / elapsed,
            transport_ms=elapsed * 1000 - ms,
            move=info[-1].split()[1],
        )


def diagnostics(evidence, work, name, players):
    model = players[0]['model_identity']
    os.environ['MSHOGI_MODEL_DIR'] = str(work / 'models')
    args = type(
        'Options',
        (),
        vars(catalog.TOOLS)
        | dict(
            suite=catalog.SOURCE / 'chess-blunders-msh161.json',
            split=None,
            chess_model=None if model == matches.CLASSICAL else model,
            movetime=None,
            out=work / f'blunders-{name}.json',
            depth=16,
            nodes=50_000,
        ),
    )()
    key = f'diagnostics/{name}/blunders.json'
    if evidence.exists(key):
        raw = evidence.get(key)
    else:
        workflow.blunders(args)
        raw = args.out.read_bytes()
        assets.put(evidence, key, raw)
    # Every listed answer is verified by native legal move generation and adjudication.
    tested = []
    for op in catalog.tactical_roots():
        label = op['id']
        r = workflow.position(args, op, prove=True)
        if not r['answers']:
            raise ValueError(f'no rules-proved immediate win at {label}')
        move = workflow.board_action(workflow.search(args, r['root']['record']), 'chess')
        tested.append(dict(id=label, answers=r['answers'], move=move, passed=move in r['answers']))
    data = decode(raw)
    return dict(
        avoided=data['avoided'],
        reference_matches=data['matched_reference'],
        positions=len(data['rows']),
        tactics=tested,
    )


def integer_parity(work, player, roots, probe='/opt/engines/chess_teacher'):
    from tools.learning import network
    import mshogi_learning as native

    model = Path(player['model_path']).read_bytes()
    identity = player['model_identity']
    cmd = ['evaluator ' + identity]
    histories = []
    for op in roots:
        moves = op['moves']
        cmd.extend(
            [
                'position startpos',
                'move ' + ' '.join(moves[:-1]),
                'eval',
                'move ' + moves[-1],
                'eval',
                'undo',
                'eval',
            ]
        )
        histories.extend([dict(moves=moves[:-1]), dict(moves=moves), dict(moves=moves[:-1])])
    args = [player['path'], '--game', 'chess', 'shell']
    run = subprocess.run(
        args,
        input='\n'.join(cmd + ['quit']) + '\n',
        env=dict(os.environ, MSHOGI_MODEL_DIR=str(work / 'models')),
        capture_output=True,
        text=True,
        check=True,
    )
    scores = [
        int(line.split()[1])
        for line in run.stdout.splitlines()
        if line.startswith('eval ') and line.endswith(identity)
    ]
    inputs = native.encode_roots(histories)
    if min(len(x[0]) for x in inputs) <= 5:
        raise ValueError(
            'parity positions must use the learned evaluator above its ending boundary'
        )
    if scores != network.integer_scores(model, inputs):
        raise ValueError('actual native integer scores differ after move or undo')
    observations = b''.join(
        encode(dict(moves=root['moves'][:-1], next=root['moves'][-1])) for root in roots
    )
    checked = subprocess.run(
        [probe, '--accumulator', player['model_path'], identity],
        input=observations,
        capture_output=True,
        check=True,
    )
    incremental = [value for line in checked.stdout.splitlines() for value in decode(line)]
    if incremental != scores:
        raise ValueError('native incremental scores differ from full evaluation after make/unmake')
    return dict(
        model=identity,
        positions=len(scores),
        families=len(roots),
        incremental_positions=len(incremental),
    )


def fixed_samples(players, roots, cpu, count, rep, work):
    measured = [[], []]
    # Give both engines each root across the two rounds.

    def one(slot):
        samples = []
        for j, root in enumerate(roots):
            player = (j + slot + rep) % 2
            samples.append(
                (
                    player,
                    bench(
                        players[player],
                        root,
                        cpu[(slot + rep) % len(cpu)] if count == 1 else cpu[slot],
                        work,
                    ),
                )
            )
        return samples

    with ThreadPoolExecutor(count) as pool:
        for rows in pool.map(one, range(count)):
            for player, sample in rows:
                measured[player].append(sample)
    return measured


def verify_child(store, cfg, work, evidence):
    """Check a new export at the campaign's already selected practical occupancy."""
    parent = decode(store.get(f'development/{cfg["extension_series"]}.json'))
    name = parent['selected'] + '-extension'
    if parent['enters_qualification'] or parent['research_decision']['action'] not in (
        'stronger-trajectories',
        'more-coverage',
    ):
        raise ValueError('development did not authorize a child fit')
    slots = decode(store.get('clock-density.json'))['slots']
    players = matches.stage_players(store, work, name)
    cpu = matches.physical_cpus()
    if not 1 <= slots <= len(cpu):
        raise ValueError('selected density exceeds exposed physical cores')
    cat = generation.load_catalog(store, cfg)
    key = f'diagnostics/{name}/performance.json'
    if evidence.exists(key):
        found = decode(evidence.get(key))
        if (
            found['parity']['model'] != players[0]['model_identity']
            or found['slots'] != slots
            or found['image'] != cfg['image']
            or found['openings_sha256'] != cfg['openings_sha256']
            or found['extension_series'] != cfg['extension_series']
        ):
            raise ValueError('child diagnostic belongs to a different model or configuration')
        return found
    parity = integer_parity(work, players[0], cat['performance'])
    tactical = diagnostics(evidence, work, name, players)
    roots = decode((catalog.SOURCE / 'bench-chess-v1.json').read_bytes())['positions']
    observed = [[], []]
    for rep in range(2):
        measured = fixed_samples(players, roots, cpu, slots, rep, work)
        for side, samples in zip(observed, measured, strict=True):
            side.extend(samples)
    result = dict(
        candidate=name,
        parity=parity,
        diagnostics=tactical,
        slots=slots,
        cpu=cpu[:slots],
        image=cfg['image'],
        openings_sha256=cfg['openings_sha256'],
        extension_series=cfg['extension_series'],
        fixed_work={str(slots): observed},
    )
    assets.put(evidence, key, encode(result))
    return dict(candidate=name, parity=parity, diagnostics=tactical, slots=slots)


def measure(store, cfg, work, index, evidence):
    entry = time.monotonic()
    cat = generation.load_catalog(store, cfg)
    name = cfg['candidates'][index]
    attempt = cfg.get('attempt', 1)
    result_key = f'diagnostics/{name}/density-attempt-{attempt}.json'
    if evidence.exists(result_key):
        return decode(evidence.get(result_key))
    players = matches.stage_players(store, work, name)
    cpu = matches.physical_cpus()
    roots = decode((catalog.SOURCE / 'bench-chess-v1.json').read_bytes())['positions']
    observed = {n: [[], []] for n in range(1, min(2, len(cpu)) + 1)}
    blocks = {n: [] for n in observed}
    for rep in range(2):
        for count in (observed if rep == 0 else reversed(observed)):
            for side, samples in zip(
                observed[count], fixed_samples(players, roots, cpu, count, rep, work), strict=True
            ):
                side.extend(samples)
            series = f'density-{name}-{count}-{rep}-{cfg.get("attempt",1)}'
            settings = cfg | dict(
                candidate=name,
                slots=count,
                partition='performance',
                series=series,
                first=rep * 2,
                end=rep * 2 + 2,
                tasks=1,
                cpu_offset=rep if count == 1 else 0,
            )
            key = f'diagnostics/{name}/{series}.json'
            if evidence.exists(key):
                blocks[count].append(decode(evidence.get(key)))
                continue
            prefix = f'matches/{series}/{name}/'
            if evidence.list(prefix):
                raise ValueError('incomplete timing block; use a new diagnostic attempt')
            start = time.monotonic()
            matches.run(store, settings, work, 0, evidence)
            seconds = time.monotonic() - start
            by_engine = [[], []]
            flags = 0
            valid = 0
            for j in range(rep * 2, rep * 2 + 2):
                prefix = f'matches/{series}/{name}/{j:05}'
                pair = decode(evidence.get(prefix + '/pair.json'))
                admitted = pair['pair_score'] is not None
                valid += int(admitted)
                for swap in range(2):
                    r = decode(evidence.get(f'{prefix}/{swap}/result.json'))
                    flags += int(r['flag_review'])
                    if admitted:
                        for i, turns in enumerate(r['telemetry']):
                            by_engine[i].extend(t[0] for t in turns)
            block = dict(seconds=seconds, depths=by_engine, flags=flags, pairs=valid)
            assets.put(evidence, key, encode(block))
            blocks[count].append(block)
    parity = integer_parity(work, players[0], cat['performance'])
    if cfg.get('classical_diagnostics', index == 0):
        classical = diagnostics(evidence, work, 'classical', players[1:])
        assets.put(evidence, 'diagnostics/classical/summary.json', encode(classical))
    result = dict(
        parity=parity,
        candidate=name,
        cpu=cpu,
        attempt=attempt,
        blocks=blocks,
        fixed_work=observed,
        diagnostics=diagnostics(evidence, work, name, players),
    )
    result['worker_seconds'] = time.monotonic() - entry
    assets.put(evidence, result_key, encode(result))
    return dict(
        name=name,
        attempt=attempt,
        worker_seconds=result['worker_seconds'],
        diagnostics=result['diagnostics'],
    )


def density_evidence(attempts, allocations):
    if len(attempts) != len(allocations) or not attempts:
        raise ValueError('each attempt needs a measured allocation lifetime')
    fixed = {}
    blocks = {}
    overhead = 0
    for attempt, allocation in zip(attempts, allocations, strict=True):
        if allocation['seconds'] < attempt['worker_seconds'] or not allocation['job']:
            raise ValueError('invalid allocation lifetime or missing Batch job')
        overhead += allocation['seconds'] - attempt['worker_seconds']
        for k, observed in attempt['fixed_work'].items():
            fixed.setdefault(k, [[], []])
            for side, samples in enumerate(observed):
                fixed[k][side].extend(samples)
            blocks.setdefault(k, []).extend(attempt['blocks'][k])
    metrics = {}
    for k, data in blocks.items():
        seconds = sum(b['seconds'] for b in data)
        pairs = sum(b['pairs'] for b in data)
        depths = [[v for b in data for v in b['depths'][i]] for i in range(2)]
        metrics[k] = dict(
            seconds=seconds,
            valid_pairs=pairs,
            flags=sum(b['flags'] for b in data),
            planned_pairs=2 * len(data),
            median_depth=[statistics.median(v) if v else None for v in depths],
            median_nps=[statistics.median(r['nps'] for r in side) for side in fixed[k]],
            valid_pairs_per_vm_hour_including_startup=3600 * pairs / (seconds + overhead),
        )
    comparison = dict(recommended=1)
    if '2' in metrics:
        solo, packed = metrics['1'], metrics['2']
        ratios = [b / a for a, b in zip(solo['median_nps'], packed['median_nps'], strict=True)]
        relative = ratios[0] / ratios[1]
        # Both deployment alternatives incur the same observed startup and teardown.
        throughput_gain = (
            packed['valid_pairs_per_vm_hour_including_startup']
            / solo['valid_pairs_per_vm_hour_including_startup']
            if solo['valid_pairs']
            else 0
        )
        conservative_gain = (
            packed['valid_pairs_per_vm_hour_including_startup']
            / (3600 * solo['valid_pairs'] / solo['seconds'])
            if solo['valid_pairs']
            else 0
        )
        complete = all(
            m['valid_pairs'] > 0 and None not in m['median_depth'] for m in (solo, packed)
        )
        fair = (
            complete
            and min(ratios) >= 0.95
            and abs(relative - 1) <= 0.03
            and throughput_gain > 1
            and packed['planned_pairs'] - packed['valid_pairs']
            <= solo['planned_pairs'] - solo['valid_pairs']
            and packed['flags'] <= solo['flags']
            and min(
                b - a for a, b in zip(solo['median_depth'], packed['median_depth'], strict=True)
            )
            >= -1
        )
        comparison = dict(
            recommended=2 if fair else 1,
            throughput_ratio=throughput_gain,
            conservative_throughput_ratio=conservative_gain,
            nps_ratio=ratios,
            relative_nps_ratio=relative,
        )
    return dict(
        comparison=comparison,
        timing=metrics,
        fixed_work=fixed,
        allocations=allocations,
        startup_teardown_upper_seconds=overhead,
        mixed_valid_pairs_per_allocation_hour=3600
        * sum(m['valid_pairs'] for m in metrics.values())
        / sum(a['seconds'] for a in allocations),
    )


def settle(store, cfg, work, evidence):
    results = {}
    for name, allocations in cfg['allocations'].items():
        attempts = [
            decode(evidence.get(f'diagnostics/{name}/density-attempt-{a["attempt"]}.json'))
            for a in allocations
        ]
        identities = {a['parity']['model'] for a in attempts}
        if len(identities) != 1 or len({a['attempt'] for a in attempts}) != len(attempts):
            raise ValueError('density comparison mixes models or repeats an attempt')
        result = density_evidence(attempts, allocations)
        assets.put(evidence, f'diagnostics/{name}/performance.json', encode(result))
        results[name] = result['comparison']
    conclusion = dict(slots=min(r['recommended'] for r in results.values()), by_candidate=results)
    assets.put(store, 'clock-density.json', encode(conclusion))
    return conclusion
