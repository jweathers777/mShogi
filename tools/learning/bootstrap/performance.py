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


def bench(player, root, cpu, directory):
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
        send('go nodes 50000')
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


def integer_parity(work, player, roots):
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
    return dict(model=identity, positions=len(scores), families=len(roots))


def measure(store, cfg, work, index, evidence):
    cat = generation.load_catalog(store, cfg)
    name = cfg['candidates'][index]
    result_key = f'diagnostics/{name}/performance.json'
    if evidence.exists(result_key):
        return decode(evidence.get(result_key))
    players = matches.stage_players(store, work, name)
    cpu = matches.physical_cpus()
    roots = decode((catalog.SOURCE / 'bench-chess-v1.json').read_bytes())['positions']
    observed = {n: [[], []] for n in range(1, min(2, len(cpu)) + 1)}
    blocks = {n: [] for n in observed}
    for rep in range(2):
        for count in (observed if rep == 0 else reversed(observed)):
            # Swap which engine gets each root, and reverse block order in round two.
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
                        observed[count][player].append(sample)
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
            prefix = f'matches/{series}/{name}/{rep*2:05}/0'
            if evidence.exists(prefix + '/report.json.gz'):
                raise ValueError('incomplete timing block; use a new diagnostic attempt')
            start = time.monotonic()
            matches.run(store, settings, work, 0, evidence)
            seconds = time.monotonic() - start
            by_engine = [[], []]
            flags = []
            for j in range(rep * 2, rep * 2 + 2):
                for swap in range(2):
                    r = decode(evidence.get(f'matches/{series}/{name}/{j:05}/{swap}/result.json'))
                    if r['score'] is None:
                        raise ValueError('incomplete performance pair')
                    flags.append(r['flag_review'])
                    for i, turns in enumerate(r['telemetry']):
                        by_engine[i].extend(t[0] for t in turns)
            block = dict(seconds=seconds, depths=by_engine, flags=sum(flags), pairs=2)
            assets.put(evidence, key, encode(block))
            blocks[count].append(block)
    timing = {}
    for count, rows in blocks.items():
        seconds = sum(b['seconds'] for b in rows)
        timing[count] = dict(
            seconds=seconds,
            depth=[statistics.median(v for b in rows for v in b['depths'][i]) for i in range(2)],
            flags=sum(b['flags'] for b in rows),
            pairs=sum(b['pairs'] for b in rows),
        )
    comparison = dict(recommended=1)
    if 2 in timing:
        nps = {
            k: [statistics.median(r['nps'] for r in side) for side in sample]
            for k, sample in observed.items()
        }
        ratio = [b / a for a, b in zip(nps[1], nps[2], strict=True)]
        speedup = timing[1]['seconds'] / timing[2]['seconds']
        relative = ratio[0] / ratio[1]
        fair = (
            min(ratio) >= 0.95
            and abs(relative - 1) <= 0.03
            and speedup > 1
            and timing[2]['flags'] <= timing[1]['flags']
            and min(b - a for a, b in zip(timing[1]['depth'], timing[2]['depth'], strict=True))
            >= -1
        )
        comparison = dict(
            recommended=2 if fair else 1, speedup=speedup, nps_ratio=ratio, relative=relative
        )
    parity = integer_parity(work, players[0], cat['performance'])
    if index == 0:
        classical = diagnostics(evidence, work, 'classical', players[1:])
        assets.put(evidence, 'diagnostics/classical/summary.json', encode(classical))
    result = dict(
        parity=parity,
        candidate=name,
        cpu=cpu,
        timing=timing,
        comparison=comparison,
        fixed_work=observed,
        diagnostics=diagnostics(evidence, work, name, players),
    )
    assets.put(evidence, result_key, encode(result))
    return dict(name=name, comparison=comparison, timing=timing, diagnostics=result['diagnostics'])
