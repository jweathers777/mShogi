"""Play paired Chess games with the native match runner, one game per CPU.

Settings of a match job (`cfg`):

- `series`: name of the measurement; evidence goes to `matches/SERIES/`;
- `bank`: reference to the list of opening rows in the campaign store
  (`id`, `family`, `source`, `moves` and optional `fen`);
- `players`: name -> `dict(model=None)` for the classical evaluator, or
  `dict(model=SHA256)` with an optional store `key` of the model file
  (without a key the file comes from the image's bundled models). An optional
  `frozen_binary` names a verified executable installed next to the standard engine;
- `candidates` and `opponent`: player names; each candidate plays the opponent;
- `first`, `end`: the bank indexes to play;
- `clock` (`'60+0.6'`) or `nodes`; `slots` games at once per task; `tasks`.

Each candidate and index is one unit. Task `t` and slot `s` play units
`t * slots + s`, then every `tasks * slots`-th unit, in index order.
"""

from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import time

from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import assets
from . import objects, shogi_matches

CLASSICAL = 'mshogi.chess.classical-texel.v2'
ENGINE = '/opt/engines/mshogi'
RUNNER = '/opt/engines/mshogi-match'
MODELS = Path('/opt/mshogi/models')
INFO = re.compile(r'^info depth (\d+) nodes (\d+) time (\d+)(?: |$)')


def physical_cpus():
    cores = {}
    for cpu in sorted(os.sched_getaffinity(0)):
        topology = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        key = tuple((topology / f).read_text().strip() for f in ('physical_package_id', 'core_id'))
        cores.setdefault(key, cpu)
    return list(cores.values())


def time_control(cfg):
    if cfg.get('nodes'):
        return 'untimed'
    base, increment = cfg['clock'].split('+')
    return {'increment': dict(initial_ns=[round(float(base) * 1e9)] * 2,
                              increment_ns=round(float(increment) * 1e9))}


def install(store, cfg, work):
    """Engine settings of every player, with model files checked by digest."""
    folder = work / 'models'
    folder.mkdir(exist_ok=True)
    players = {}
    shogi = cfg.get('game') == 'shogi'
    option = 'ShogiEvaluator' if shogi else 'ChessEvaluator'
    classical = shogi_matches.CLASSICAL if shogi else CLASSICAL
    for name, player in cfg['players'].items():
        model = player.get('model')
        options = [dict(name='Hash', value=str(cfg.get('hash_mb', 64)))]
        if model is None:
            options.append(dict(name=option, value='classical'))
            path = None
        else:
            data = store.get(player['key']) if player.get('key') else (MODELS / f'{model}.nnue').read_bytes()
            if digest(data) != model:
                raise ValueError(f'model file of {name} differs from its digest')
            path = folder / f'{model}.nnue'
            path.write_bytes(data)
            options.append(dict(name=option, value=model))
        executable = ENGINE
        if binary := player.get('frozen_binary'):
            executable = str(Path(ENGINE).with_name(assets.checked_id(binary)))
            if file_hash(executable) != binary:
                raise ValueError(f'frozen executable of {name} differs from its digest')
        players[name] = dict(path=executable, args=['--game', 'shogi', 'usi'] if shogi else ['--game', 'chess', 'uci'], options=options,
                             model_path=str(path) if path else None,
                             model_identity=model or classical, deterministic=True)
    return players


def config(label, opening, players, swap, cfg):
    if cfg.get('game') == 'shogi':
        return shogi_matches.config(label, opening, players, swap, cfg)
    return dict(
        schema_version=1,
        id=label,
        engines=players[::-1] if swap else players,
        openings=[dict(id=opening['id'], fen=opening.get('fen'), moves=opening.get('moves', []))],
        io=dict(line_bytes=4096, queued_lines=32, transcript_bytes=262144, stderr_bytes=16384,
                command_bytes=4096),
        paired=False,
        claim_policy='auto_claim',
        time_control=time_control(cfg),
        work=dict(depth=None, nodes=cfg.get('nodes'), movetime_ms=None),
        max_plies=len(opening.get('moves', [])) + 500,
        watchdogs=dict(handshake_ms=5000, ready_ms=5000, response_ms=400000, write_ms=2000,
                       cleanup_ms=1000),
    )


def portable(request, observed=None):
    """Use file identities in place of working paths."""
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


def inspect(report, expected, swap, cfg):
    if cfg.get('game') == 'shogi':
        return shogi_matches.inspect(report, expected)
    if portable(report['config'], report['engine_identities']) != portable(expected):
        raise ValueError('recorded match configuration differs from the requested game')
    (game,) = report['games']
    (summary,) = report['summaries']
    issues = []
    if game['failure'] or game['diagnostic_failures'] or game['transcript']['truncated']:
        issues.append('runner failure or incomplete protocol')
    for child in game['engines']:
        if child['cleanup_failures'] or child.get('retirement_failure') or child['identity_truncated']:
            issues.append('engine lifecycle or identity failure')
    entries = game['transcript']['entries']
    telemetry = []
    for i, identity in enumerate(report['engine_identities']):
        player = expected['engines'][i]
        if (identity['executable']['sha256'] != file_hash(player['path'])
                or identity['model_identity'] != player['model_identity']):
            issues.append('engine identity mismatch')
        if player['model_path'] and (identity['model'] or {}).get('sha256') != player['model_identity']:
            issues.append('model file mismatch')
        lines = [e for e in entries if e['engine'] == i]
        if not any(e['text'] == f"info string ChessEvaluator {player['model_identity']}" for e in lines):
            issues.append('missing evaluator acknowledgement')
        commands = [e['text'] for e in lines if e['direction'] == 'command']
        hash_option = next(o['value'] for o in player['options'] if o['name'] == 'Hash')
        if f'setoption name Hash value {hash_option}' not in commands:
            issues.append('missing hash configuration')
        for command in (c for c in commands if c.startswith('go ')):
            words = command.split()[1:]
            if cfg.get('nodes'):
                valid = words == ['nodes', str(cfg['nodes'])]
            else:
                valid = (len(words) == 8 and set(words[::2]) == {'wtime', 'btime', 'winc', 'binc'}
                         and all(x.isdecimal() for x in words[1::2]))
                if valid:
                    clocks = dict(zip(words[::2], map(int, words[1::2]), strict=True))
                    increment = expected['time_control']['increment']['increment_ns'] // 1_000_000
                    valid = clocks['winc'] == clocks['binc'] == increment
            if not valid:
                issues.append('wrong search limits')
        telemetry.append([tuple(map(int, m.groups())) for e in lines if (m := INFO.match(e['text']))])
    conclusion = game['conclusion']
    clean = game['stop'] == 'chess_conclusion' and summary['unscored'] == 0 and not issues
    flag = conclusion is not None and ('time' in str(conclusion).lower() or 'flag' in str(conclusion).lower())
    return dict(
        score=(summary['wins'][int(swap)] + 0.5 * summary['draws']) if clean else None,
        issues=sorted(set(issues)),
        flag_review=flag,
        stop=game['stop'],
        conclusion=conclusion,
        telemetry=telemetry[::-1] if swap else telemetry,
    )


def validated(evidence, key, result):
    """A flagged or faulty game counts only with a matching technical review."""
    if result['issues'] or result['flag_review']:
        review_key = f'{key}/technical-review.json'
        if not evidence.exists(review_key):
            raise ValueError(f'inspect technical or flag evidence at {key}')
        review = decode(evidence.get(review_key))
        if (review.get('report_sha256') != result['report_sha256'] or not review.get('reason')
                or review.get('disposition') not in ('genuine-clock-loss', 'unscored')):
            raise ValueError(f'invalid technical disposition for {key}')
        if review['disposition'] == 'unscored':
            return dict(result, score=None)
        if result['issues'] or not result['flag_review'] or result['score'] is None:
            raise ValueError('only a clean verified clock conclusion can count as a clock loss')
    return result


def failed_attempt(evidence, key, request_id, opening, swap):
    """A reviewed technical attempt stays in the audit trail when work resumes."""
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
            return prefix, dict(score=None, issues=[], flag_review=False, stop='unscored_technical',
                                conclusion=None, telemetry=[[], []], opening=opening['id'],
                                family=opening['family'], swapped=swap, request_sha256=request_id,
                                failure_sha256=digest(raw))
        if review.get('disposition') != 'retry-before-play' or not failure['proven_before_play']:
            raise ValueError(f'only a verified pre-play failure can be retried at {prefix}')
        attempt += 1


def game(evidence, key, work, opening, players, swap, cpu, cfg, environment):
    local = work / key
    local.mkdir(parents=True, exist_ok=True)
    report = local / 'report.json'
    conf = local / 'config.json'
    request = config('match-' + opening['id'], opening, players, swap, cfg)
    request_id = digest(encode(dict(config=portable(request), family=opening['family'],
                                    swapped=swap, environment=environment)))
    request['id'] = 'match-' + request_id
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
    run, replay = ('shogi-match', 'shogi-match-replay') if cfg.get('game') == 'shogi' else ('run', 'replay')
    if evidence.exists(raw_key):
        report.write_bytes(gzip.decompress(evidence.get(raw_key)))
    else:
        command = ['taskset', '-c', str(cpu), RUNNER, run, str(conf), str(report)]
        try:
            subprocess.run(command, env=env, capture_output=True, check=True, timeout=request.get('max_game_ms', 570000)/1000 + 30)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            partial = report.read_bytes() if report.is_file() else b''
            if partial:
                assets.put(evidence, attempt + '/partial-report.json.gz', gzip.compress(partial, mtime=0))
            # Only a call that never started taskset proves that no game began.
            failure = dict(request_sha256=request_id, proven_before_play=isinstance(exc, OSError),
                           error=str(exc),
                           stderr=(getattr(exc, 'stderr', None) or b'')[-4000:].decode(errors='replace'),
                           partial_sha256=digest(partial) if partial else None)
            assets.put(evidence, attempt + '/failure.json', encode(failure))
            raise
        assets.put(evidence, raw_key, gzip.compress(report.read_bytes(), compresslevel=3, mtime=0))
    try:
        subprocess.run([RUNNER, replay, str(report)], check=True, capture_output=True, timeout=180)
        result = inspect(decode(report.read_bytes()), request, swap, cfg)
    except (OSError, ValueError, TypeError, KeyError, IndexError, subprocess.SubprocessError) as exc:
        failure = dict(request_sha256=request_id, proven_before_play=False, error=str(exc),
                       stage='report-verification', report_key=raw_key, report_sha256=file_hash(report))
        assets.put(evidence, attempt + '/failure.json', encode(failure))
        raise
    result.update(request_sha256=request_id, report_key=raw_key, opening=opening['id'],
                  family=opening['family'], swapped=swap, seconds=time.monotonic() - before,
                  report_sha256=file_hash(report))
    assets.put(evidence, result_key, encode(result))
    return validated(evidence, key, result)


def protocol(cfg, players, candidate, environment):
    """The configuration that every pair of one candidate in a series shares."""
    defaults = config('series', dict(id='catalog', moves=[]),
                      [players[candidate], players[cfg['opponent']]], False, cfg)
    return dict(environment, candidate=candidate, opponent=cfg['opponent'],
                bank_sha256=cfg['bank']['sha256'], config=portable(defaults))


def pair_key(series, candidate, i):
    return f'matches/{series}/{candidate}/{i:05}'


def units(cfg):
    return [(c, i) for i in range(cfg['first'], cfg['end']) for c in cfg['candidates']]


def run(store, evidence, cfg, work, index, observer=None):
    """Play this task's units. `observer(candidate)` may stop a series early."""
    bank = objects.fetch(store, cfg['bank'])
    cpus = physical_cpus()
    count = cfg['slots']
    if not 1 <= count <= len(cpus):
        raise ValueError('requested clock density exceeds exposed physical cores')
    players = install(store, cfg, work)
    environment = dict(image=cfg['image'], slots=count, runner_sha256=file_hash(RUNNER))
    identities = {}
    for candidate in cfg['candidates']:
        raw = encode(protocol(cfg, players, candidate, environment))
        identities[candidate] = digest(raw)
        assets.put(evidence, f"matches/{cfg['series']}/{candidate}/configuration.json", raw)
    plan = units(cfg)

    def worker(slot):
        played = 0
        watch = observer(identities) if observer else None
        for candidate, i in plan[index * count + slot::cfg['tasks'] * count]:
            if watch and watch.advance():
                break
            opening = bank[i]
            prefix = pair_key(cfg['series'], candidate, i)
            results = [game(evidence, f'{prefix}/{int(swap)}', work, opening,
                            [players[candidate], players[cfg['opponent']]], swap, cpus[slot], cfg,
                            environment)
                       for swap in (False, True)]
            scores = [r['score'] for r in results]
            row = dict(configuration_sha256=identities[candidate], i=i, opening=opening['id'],
                       family=opening['family'], source=opening.get('source'), scores=scores,
                       pair_score=None if None in scores else sum(scores) / 2,
                       game_work=[dict(swapped=r['swapped'], players=r['telemetry'],
                                       flag=r['flag_review'], score=r['score']) for r in results])
            assets.put(evidence, f'{prefix}/pair.json', encode(row))
            played += 1
            print(json.dumps(dict(series=cfg['series'], candidate=candidate, pair=i)), flush=True)
        if watch:
            watch.advance()
        return played

    with ThreadPoolExecutor(count) as pool:
        played = sum(pool.map(worker, range(count)))
    return dict(pairs=played, slots=count, cpus=cpus[:count])


def read(store, evidence, cfg, candidate, first=None, end=None):
    """Stored pair rows of one candidate, checked against the series settings."""
    bank = objects.fetch(store, cfg['bank'])
    raw = evidence.get(f"matches/{cfg['series']}/{candidate}/configuration.json")
    stored = decode(raw)
    if (stored['candidate'], stored['opponent'], stored['bank_sha256'], stored['slots'],
            stored['image']) != (candidate, cfg['opponent'], cfg['bank']['sha256'], cfg['slots'],
                                 cfg['image']):
        raise ValueError('match evidence belongs to another candidate, opponent, bank, image or density')
    engines = stored['config']['engines']
    for engine, name in zip(engines, (candidate, cfg['opponent']), strict=True):
        player = cfg['players'][name]
        if player.get('frozen_binary') and engine['executable_sha256'] != player['frozen_binary']:
            raise ValueError(f'match evidence used another frozen executable for {name}')
        if engine['model_sha256'] != player.get('model'):
            raise ValueError(f'match evidence used another model for {name}')
    if cfg.get('game') == 'shogi':
        if stored['config'].get('clock') != shogi_matches.clock(cfg) or stored['config'].get('profile') != shogi_matches.PROFILE:
            raise ValueError('match evidence used another Shogi clock or profile')
    elif (stored['config']['work'] != dict(depth=None, nodes=cfg.get('nodes'), movetime_ms=None)
          or stored['config']['time_control'] != time_control(cfg)):
        raise ValueError('match evidence used other clock or work limits')
    identity = digest(raw)

    def one(i):
        key = pair_key(cfg['series'], candidate, i) + '/pair.json'
        if not evidence.exists(key):
            raise ValueError(f'pair was not played: {key}')
        row = decode(evidence.get(key))
        if row.get('configuration_sha256') != identity:
            raise ValueError('pair belongs to another measurement configuration')
        if (row['i'], row['opening'], row['family']) != (i, bank[i]['id'], bank[i]['family']):
            raise ValueError(f"wrong pair identity at {cfg['series']}/{i}")
        return row

    first = cfg['first'] if first is None else first
    end = cfg['end'] if end is None else end
    with ThreadPoolExecutor(12) as pool:
        return list(pool.map(one, range(first, end)))
