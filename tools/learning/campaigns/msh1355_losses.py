"""History-preserving child comparisons with the frozen Chu judge."""

from concurrent.futures import ThreadPoolExecutor
import gzip
from pathlib import Path
import subprocess

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning.campaign import objects
from . import msh1355 as study

ENGINES = Path('/opt/engines')
CLASSICAL = 'mshogi.chu.material-placement.v1'
SIDES = ('sente', 'gote')
MAX_NODES = 5_000_000


def native(args, value):
    return subprocess.check_output([str(arg) for arg in args], input=encode(value), timeout=240)


def prepare(record, moves=()):
    return decode(
        native(
            [ENGINES / 'strength', 'position', study.PROFILE, 0, 0, 'prepare'],
            dict(record=record, moves=list(moves)),
        )
    )


def judge(envelope, depth, nodes, side):
    # A fresh engine process has a fresh table. The GUI bridge's 60 s
    # watchdog can cut off 5M-node searches on this CPU. Use that same
    # engine protocol directly so the declared node limit controls the judge.
    request = dict(
        protocol=7,
        context=dict(
            purpose=dict(kind='engine_turn'),
            request_id=1,
            session_version=1,
            game=envelope,
            limits=dict(depth=depth, nodes=nodes),
        ),
    )
    reply = decode(native([ENGINES / 'mshogi', 'internal-search'], request))
    if reply['protocol'] != 7 or bytes(reply['request_digest']).hex() != digest(encode(request)[:-1]):
        raise ValueError('classical observation belongs to another request')
    response = reply['result']
    if response['kind'] != 'chu':
        raise ValueError('judge returned another game')
    result = response['result']
    t = result['telemetry']
    if (
        t['perspective'] != side
        or t['evaluator_id'] != CLASSICAL
        or t['completed_depth'] == 0
        or t['score'] is None
    ):
        raise ValueError('classical judge returned an invalid observation')
    return dict(result, depth_limit=depth, node_limit=nodes)


def two_children(children, depth, nodes, side):
    opponent = SIDES[1 - SIDES.index(side)]
    values = [judge(c['root']['record'], depth, nodes, opponent) for c in children]
    # Negation maps the child score to the parent mover. Mate distances here
    # are measured from the child, equally for both candidate moves.
    scores = [-v['telemetry']['score'] for v in values]
    return dict(search=values, mover_scores=scores, advantage=scores[1] - scores[0])


def sufficient(pair, *, depth=None, original=None):
    for result in pair['search']:
        if result['kind'] == 'finished':
            continue
        t = result['telemetry']
        if depth is not None and t['completed_depth'] != depth:
            return False
        if original is not None and t['nodes'] <= original:
            return False
    return True


def scan(raw, model, number, swapped, source_ref):
    from .msh1355_audit import integer_board_score

    game = decode(raw)
    native([ENGINES / 'chu_learned_match', '--replay'], game)
    opening = game['settings']['opening']
    side = SIDES[swapped]
    if (
        game['settings']['evaluators'][swapped] != model['id']
        or game['settings']['evaluators'][1 - swapped] != CLASSICAL
        or game['stop'] != 'conclusion'
        or game['conclusion']['winner'] == side
    ):
        raise ValueError('archived game has the wrong model, opponent or result')
    events = game['record']['events']
    first = len(opening['events'])
    if len(events) != first + len(game['turns']) or events[:first] != opening['events']:
        raise ValueError('pilot prefix differs from its opening')
    report = dict(
        family=number,
        swapped=swapped,
        model=model['id'],
        source=source_ref,
        conclusion=game['conclusion'],
        inspected=0,
        matched_move=0,
        cheap_incomplete=0,
        cheap_crossings=[],
        stable=None,
    )
    for ply, turn in enumerate(game['turns']):
        if turn['side'] != swapped:
            continue
        report['inspected'] += 1
        record = dict(game['record'], events=events[: first + ply])
        parent = prepare(record)
        root = judge(parent['root']['record'], 6, 1_000_000, side)
        if root['telemetry']['completed_depth'] < 6:
            report['cheap_incomplete'] += 1
            continue
        alternative = root['choice']
        if alternative == turn['action']:
            report['matched_move'] += 1
            continue
        children = [prepare(record, [action]) for action in (turn['action'], alternative)]
        short = []
        for depth in (5, 7):
            pair = two_children(children, depth, 1_000_000, side)
            if not sufficient(pair, depth=depth):
                report['cheap_incomplete'] += 1
                break
            if pair['advantage'] < 100:
                break
            short.append(pair)
        if len(short) < 2:
            continue
        # A capped 5M-node player can be censored. Do not treat equality of
        # work, duplicate budgets or an incomplete judge as stronger evidence.
        budgets = [
            min(MAX_NODES, max(100_000, turn['nodes'] * 2)),
            min(MAX_NODES, max(200_000, turn['nodes'] * 4)),
        ]
        if budgets[0] == budgets[1] and turn['nodes'] + 1 < MAX_NODES:
            budgets[0] = (turn['nodes'] + MAX_NODES) // 2
        checks = [two_children(children, 64, n, side) for n in dict.fromkeys(budgets)]
        stable = len(checks) == 2 and all(
            sufficient(c, original=turn['nodes']) and c['advantage'] >= 100 for c in checks
        )
        detail = dict(
            ply=ply + 1,
            record=record,
            mover=side,
            played=turn,
            alternative=alternative,
            judge_root=root,
            children=[c['position'] for c in children],
            mover_static=[-integer_board_score(model, c['position']) for c in children],
            cheap=short,
            verification=checks,
            stable=stable,
        )
        report['cheap_crossings'].append(detail)
        if stable:
            report['stable'] = ply + 1
            break
    return report


def losses(store, cfg, work, index):
    from .msh1355_audit import load_model

    source = gcp.GCSStore(study.PILOT)
    evidence = gcp.GCSStore(study.PILOT_EVIDENCE)
    models = {name: load_model(source, name, floating=False) for name in study.FITS}
    selected = study.FAMILIES[index :: cfg['tasks']]

    def game(args):
        number, name, swapped = args
        stem = f'screen/{name}/{number:03d}/swap-{swapped}'
        target = 'losses/' + stem + '.json.gz'
        if store.exists(target):
            prior = objects.get(store, target)
            if prior['model'] != models[name]['id']:
                raise ValueError('existing game analysis references another model')
            return dict(key=target, stable=prior['stable'])
        meta = objects.get(evidence, stem + '.result.json')
        raw = gzip.decompress(evidence.get(stem + '.json.gz'))
        if (meta['number'], meta['swapped'], meta['score'], meta['report_sha256']) != (
            number,
            bool(swapped),
            0,
            digest(raw),
        ):
            raise ValueError('archived game or pilot result digest differs')
        result = scan(
            raw,
            models[name],
            number,
            swapped,
            dict(key=stem + '.json.gz', sha256_uncompressed=digest(raw), family=meta['family']),
        )
        ref = objects.save(store, target, result)
        return dict(**ref, stable=result['stable'], inspected=result['inspected'])

    with ThreadPoolExecutor(max_workers=2) as threads:
        games = list(threads.map(game, [(n, f, s) for n in selected for f in study.FITS for s in (0, 1)]))
    return dict(games=games, judge_sha256=file_hash(ENGINES / 'mshogi'))
