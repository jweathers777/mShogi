"""Run one native, replayed Chess color game per report on an isolated CPU."""

from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import time

from tools.experiments.core import decode, digest, encode, file_hash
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


def stage_players(store, work, name, opponent='classical'):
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
    def stage(label):
        if label == 'classical':
            return classical
        fit = decode(store.get(f'fits/{label}.json'))['run']
        model = fit['model_id']
        _, data = lifecycle.read_model_export(work, model, fit['export_id'], lifecycle.store())
        folder = work / 'models'
        folder.mkdir(exist_ok=True)
        path = folder / (model + '.nnue')
        path.write_bytes(data)
        return dict(
            classical,
            options=[dict(name='Hash', value='64'), dict(name='ChessEvaluator', value=model)],
            model_identity=model,
            model_path=str(path),
        )

    return [stage(name), stage(opponent)]


def config(label, opening, players, swap, nodes=None):
    if nodes:
        clock = 'untimed'
    else:
        clock = {'increment': dict(initial_ns=[60_000_000_000] * 2, increment_ns=600_000_000)}
    return dict(
        schema_version=1,
        id=label,
        engines=players[::-1] if swap else players,
        openings=[dict(id=opening['id'], fen=opening.get('fen'), moves=opening.get('moves', []))],
        io=dict(
            line_bytes=4096,
            queued_lines=32,
            transcript_bytes=262144,
            stderr_bytes=16384,
            command_bytes=4096,
        ),
        paired=False,
        claim_policy='auto_claim',
        time_control=clock,
        work=dict(depth=None, nodes=nodes, movetime_ms=None),
        max_plies=len(opening['moves']) + 500,
        watchdogs=dict(
            handshake_ms=5000, ready_ms=5000, response_ms=400000, write_ms=2000, cleanup_ms=1000
        ),
    )


def portable(request, observed=None):
    """Use actual file identities in place of ephemeral working paths."""
    players = []
    for i, engine in enumerate(request['engines']):
        player = dict(engine)
        executable = player.pop('path')
        model = player.pop('model_path')
        if observed is None:
            player['executable_sha256'] = file_hash(executable)
            player['model_sha256'] = file_hash(model) if model else None
        else:
            identity = observed[i]
            player['executable_sha256'] = identity['executable']['sha256']
            player['model_sha256'] = (identity['model'] or {}).get('sha256')
        players.append(player)
    return dict(request, engines=players)


def bind(request, opening, swap, environment):
    identity = digest(
        encode(
            dict(
                config=portable(request),
                family=opening['family'],
                swapped=swap,
                environment=environment,
            )
        )
    )
    request['id'] = 'bootstrap-' + identity
    return identity


def inspect(report, expected, swap, nodes):
    if portable(report['config'], report['engine_identities']) != portable(expected):
        raise ValueError('recorded match configuration differs from the requested game')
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
                if valid:
                    clocks = dict(zip(words[::2], map(int, words[1::2]), strict=True))
                    increment = expected['time_control']['increment']['increment_ns'] // 1_000_000
                    valid = clocks['winc'] == clocks['binc'] == increment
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


def failed_attempt(evidence, key, request_id, opening, swap):
    """A reviewed technical attempt remains in the audit trail even if work resumes."""
    attempt = 1
    while True:
        prefix = f'{key}/attempts/{attempt}'
        failure_key = prefix + '/failure.json'
        if not evidence.exists(failure_key):
            return prefix, None
        raw = evidence.get(failure_key)
        failure = decode(raw)
        if failure['request_sha256'] != request_id:
            raise ValueError(f'failed attempt belongs to a different match at {prefix}')
        review_key = prefix + '/technical-review.json'
        if not evidence.exists(review_key):
            raise ValueError(f'inspect failed attempt at {prefix}')
        review = decode(evidence.get(review_key))
        if review.get('failure_sha256') != digest(raw) or not review.get('reason'):
            raise ValueError(f'invalid failure disposition at {prefix}')
        if review.get('disposition') == 'unscored':
            return prefix, dict(
                score=None,
                issues=[],
                flag_review=False,
                stop='unscored_technical',
                conclusion=None,
                telemetry=[[], []],
                opening=opening['id'],
                family=opening['family'],
                swapped=swap,
                request_sha256=request_id,
                failure_sha256=digest(raw),
            )
        if review.get('disposition') != 'retry-before-play' or not failure['proven_before_play']:
            raise ValueError(f'only a verified pre-play failure can be retried at {prefix}')
        attempt += 1


def game(evidence, key, work, opening, players, swap, cpu, nodes, environment):
    local = work / key
    local.mkdir(parents=True, exist_ok=True)
    report = local / 'report.json'
    conf = local / 'config.json'
    request = config('bootstrap-' + opening['id'], opening, players, swap, nodes)
    request_id = bind(request, opening, swap, environment)
    result_key = f'{key}/result.json'
    if evidence.exists(result_key):
        previous = decode(evidence.get(result_key))
        if previous.get('request_sha256') != request_id:
            raise ValueError(f'cached result belongs to a different match at {key}')
        return validated(evidence, key, previous)
    attempt, unscored = failed_attempt(evidence, key, request_id, opening, swap)
    if unscored is not None:
        assets.put(evidence, result_key, encode(unscored))
        return unscored
    raw_key = f'{attempt}/report.json.gz'
    conf.write_bytes(encode(request))
    before = time.monotonic()
    env = dict(os.environ, MSHOGI_MODEL_DIR=str(work / 'models'))
    if evidence.exists(raw_key):
        report.write_bytes(gzip.decompress(evidence.get(raw_key)))
    else:
        command = ['taskset', '-c', str(cpu), RUNNER, 'run', str(conf), str(report)]
        try:
            subprocess.run(command, env=env, capture_output=True, check=True, timeout=600)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            partial = report.read_bytes() if report.is_file() else b''
            if partial:
                assets.put(
                    evidence, attempt + '/partial-report.json.gz', gzip.compress(partial, mtime=0)
                )
            # A syscall that never launched taskset proves no game began. A
            # controller exit or timeout with missing evidence cannot prove this.
            preplay = isinstance(exc, OSError)
            failure = dict(
                request_sha256=request_id,
                proven_before_play=preplay,
                error=str(exc),
                stderr=(getattr(exc, 'stderr', None) or b'')[-4000:].decode(errors='replace'),
                partial_sha256=digest(partial) if partial else None,
            )
            assets.put(evidence, attempt + '/failure.json', encode(failure))
            raise
        assets.put(evidence, raw_key, gzip.compress(report.read_bytes(), compresslevel=3, mtime=0))
    try:
        subprocess.run(
            [RUNNER, 'replay', str(report)], check=True, capture_output=True, timeout=180
        )
        result = inspect(decode(report.read_bytes()), request, swap, nodes)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        subprocess.SubprocessError,
    ) as exc:
        failure = dict(
            request_sha256=request_id,
            proven_before_play=False,
            error=str(exc),
            stage='report-verification',
            report_key=raw_key,
            report_sha256=file_hash(report),
        )
        assets.put(evidence, attempt + '/failure.json', encode(failure))
        raise
    result.update(
        request_sha256=request_id,
        report_key=raw_key,
        opening=opening['id'],
        family=opening['family'],
        swapped=swap,
        seconds=time.monotonic() - before,
        report_sha256=file_hash(report),
    )
    assets.put(evidence, result_key, encode(result))
    return validated(evidence, key, result)


def run(store, cfg, work, index, evidence, formal_plan=None):
    cat = generation.load_catalog(store, cfg)
    openings = cat[cfg['partition']]
    cpus = physical_cpus()
    offset = cfg.get('cpu_offset', 0) % len(cpus)
    cpus = cpus[offset:] + cpus[:offset]
    count = cfg['slots']
    if not 1 <= count <= len(cpus):
        raise ValueError('requested clock density exceeds exposed physical cores')
    players = stage_players(store, work, cfg['candidate'], cfg.get('opponent', 'classical'))
    environment = dict(
        image=cfg['image'], slots=count, runner_sha256=file_hash(RUNNER), partition=cfg['partition']
    )
    defaults = config('series', dict(id='catalog', moves=[]), players, False, cfg.get('nodes'))
    protocol = dict(
        environment,
        candidate=cfg['candidate'],
        openings_sha256=cfg['openings_sha256'],
        config=portable(defaults),
    )
    protocol_raw = encode(protocol)
    series_id = digest(protocol_raw)
    assets.put(
        evidence, f"matches/{cfg['series']}/{cfg['candidate']}/configuration.json", protocol_raw
    )
    from . import formal

    if cfg['partition'] == 'qualification' and formal_plan is None:
        formal_plan = formal.verify_plan(store, cfg)

    def worker(slot):
        rows = []
        observer = (
            formal.Observer(
                evidence,
                cfg['series'],
                cfg['candidate'],
                openings,
                formal_plan['maximum'],
                series_id,
            )
            if formal_plan
            else None
        )
        for i in range(cfg['first'] + (index * count + slot), cfg['end'], cfg['tasks'] * count):
            if observer and observer.advance():
                break
            pair = []
            game_work = []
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
                    environment,
                )
                pair.append(r['score'])
                if cfg.get('study_telemetry'):
                    game_work.append(
                        dict(
                            swapped=swap,
                            players=r['telemetry'],
                            flag=r['flag_review'],
                            score=r['score'],
                        )
                    )
            score = None if None in pair else sum(pair) / 2
            result = dict(
                configuration_sha256=series_id,
                i=i,
                opening=openings[i]['id'],
                family=openings[i]['family'],
                scores=pair,
                pair_score=score,
            )
            if cfg.get('study_telemetry'):
                result['game_work'] = game_work
            assets.put(evidence, f'{prefix}/pair.json', encode(result))
            rows.append(result)
            print(json.dumps(dict(pair=i, series=cfg['series'])), flush=True)
        if observer:
            observer.advance()
        return len(rows)

    with ThreadPoolExecutor(count) as pool:
        completed = sum(pool.map(worker, range(count)))
    return dict(pairs=completed, slots=count, cpus=cpus[:count])
