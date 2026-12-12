"""Clocked Standard Shogi campaign games through the replay-checked native USI runner."""
from tools.experiments.core import file_hash

PROFILE = 'mshogi.shogi.csa36.v1'
CLASSICAL = 'mshogi.shogi.material-placement.v1'


def clock(cfg):
    base, inc = map(float, cfg['clock'].split('+'))
    return dict(base_ms=round(base * 1000), increment_ms=round(inc * 1000))


def config(label, opening, players, swap, cfg):
    return dict(schema_version=1, profile=PROFILE, id=label, engines=players,
                opening=dict(id=opening['id'], sfen=opening.get('sfen'), moves=opening.get('moves', [])),
                sente=int(swap), clock=clock(cfg), grace_ms=0, max_game_ms=cfg.get('max_game_ms', 600000),
                watchdogs=dict(handshake_ms=5000, ready_ms=5000, response_ms=400000,
                               write_ms=2000, cleanup_ms=1000),
                io=dict(line_bytes=4096, queued_lines=32, transcript_bytes=1048576,
                        stderr_bytes=16384, command_bytes=4096))


def inspect(report, expected):
    from .matches import INFO, portable
    if portable(report['config'], report['identities']) != portable(expected):
        raise ValueError('recorded Shogi configuration differs from the requested game')
    issues = []
    if report['stop'] == 'time_limit':
        issues.append('Shogi game watchdog expired')
    if report['stop'] == 'unresolved':
        issues.append('Shogi game remained unresolved')
    if report['failure'] or not report['traffic_complete']:
        issues.append('runner failure or incomplete USI traffic')
    for child in report['processes']:
        observation = child['observation']
        if observation['cleanup_failures'] or observation.get('retirement_failure') or observation['identity_truncated']:
            issues.append('engine lifecycle or identity failure')
    telemetry = []
    for i, engine in enumerate(expected['engines']):
        observed = report['identities'][i]
        if (observed['model_identity'] != engine['model_identity']
                or observed['executable']['sha256'] != file_hash(engine['path'])
                or (engine['model_path'] and (observed['model'] or {}).get('sha256') != engine['model_identity'])):
            issues.append('engine or model identity mismatch')
        lines = [e['text'] for e in report['traffic'] if e['engine'] == i and e['direction'] == 'response']
        if f"info string ShogiEvaluator {engine['model_identity']}" not in lines:
            issues.append('missing evaluator acknowledgement')
        telemetry.append([tuple(map(int, match.groups())) for line in lines if (match := INFO.match(line))])
    clean = report['stop'] == 'game_conclusion' and report['engine_score'] is not None and not issues
    return dict(score=report['engine_score'][0] / 2 if clean else None, issues=sorted(set(issues)),
                flag_review=report['stop'] == 'clock_exhausted', stop=report['stop'], conclusion=report['conclusion'], telemetry=telemetry)
