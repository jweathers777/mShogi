"""Audit preselected training histories with fresh native teacher and reply searches."""

import collections
from concurrent.futures import ThreadPoolExecutor
import gzip
import math
import statistics
import subprocess

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate
from . import generation

SEARCHES = dict(
    weak=[8, 4096], strong=[10, 16384], cheap=[16, 32768], medium=[16, 131072], deep=[16, 524288]
)


def selected(row, opening):
    # Sampling uses ply and seed only, including teacher attempts with no finite label.
    game = row['game']
    plies = [p for p, _, _ in game['teacher_work']]
    cells = collections.defaultdict(list)
    for p in plies:
        cells[min(3, 4 * p // max(1, len(game['moves'])))].append(p)
    for cell, values in sorted(cells.items()):
        h = digest(encode([row['seed'], cell, 'audit']))
        p = values[int(h[:16], 16) % len(values)]
        yield row, opening, p


def probe(item):
    row, opening, p = item
    game = row['game']
    req = dict(moves=opening['moves'] + game['moves'][:p], searches=SEARCHES, reply=[16, 524288])
    done = subprocess.run(
        ['/opt/engines/chess_teacher'], input=encode(req), capture_output=True, check=True
    )
    data = decode(done.stdout)
    original = next((r for r in game['samples'] if r['ply'] == p), None)
    if original is not None and data['searches']['medium']['score'] != original['teacher_cp']:
        raise ValueError(f'fresh teacher disagrees with stored label at {opening["id"]} ply {p}')
    strong = row['settings']['play_nodes'] == 16384
    choice = data['searches']['strong' if strong else 'weak']
    if choice['action'] != game['moves'][p] and not (
        choice['depth'] == 0 and p in game['fallback_plies']
    ):
        raise ValueError(f'fresh fixed-work play disagrees at {opening["id"]} ply {p}')
    white = game['first_score_twice']
    side = (len(opening['moves']) + p) % 2
    result = None if white is None else (2 - white if side else white) / 2
    return dict(
        id=opening['id'],
        family=opening['family'],
        ply=p,
        side=side,
        source=opening['id'].split('-')[0],
        strong=strong,
        result=result,
        **data,
    )


def collect(store, cfg, index):
    cat = generation.load_catalog(store, cfg)
    starts = cat['starts']
    samples = []
    eligible_games = 0
    for start in range(0, cfg['end'], generation.CHUNK):
        for row in generation.load_chunk(store, start):
            op = starts[row['index']]
            if generate.partition(op['family']) == 'train' and eligible_games < 256:
                if eligible_games % cfg['tasks'] == index:
                    samples.extend(selected(row, op))
                eligible_games += 1
    if eligible_games != 256:
        raise ValueError('incomplete training audit prefix')
    with ThreadPoolExecutor(cfg['workers']) as pool:
        out = list(pool.map(probe, samples))
    packed = gzip.compress(b''.join(encode(r) for r in out), mtime=0)
    assets.put(store, f'audit/part-{index}.jsonl.gz', packed)
    return dict(positions=len(out), task=index, sha256=digest(packed))


def probability(cp):
    return 1 / (1 + 10 ** (-0.95 * cp / 400))


def cluster(values):
    by_family = collections.defaultdict(list)
    for family, value in values:
        by_family[family].append(value)
    means = [statistics.mean(v) for v in by_family.values()]
    if not means:
        return dict(n=0, families=0, mean=None, se=None)
    return dict(
        n=sum(map(len, by_family.values())),
        families=len(means),
        mean=statistics.mean(means),
        se=statistics.stdev(means) / math.sqrt(len(means)) if len(means) > 1 else None,
    )


def arm_comparison(rows):
    by_family = collections.defaultdict(lambda: collections.defaultdict(list))
    for family, strong, value in rows:
        by_family[family][strong].append(value)
    weak = {f: statistics.mean(v[False]) for f, v in by_family.items() if False in v}
    strong = {f: statistics.mean(v[True]) for f, v in by_family.items() if True in v}
    if not weak or not strong:
        return dict(families=len(by_family), shared=0)
    w, s = statistics.mean(weak.values()), statistics.mean(strong.values())
    impact = [
        ((weak[f] - w) / len(weak) if f in weak else 0)
        - ((strong[f] - s) / len(strong) if f in strong else 0)
        for f in by_family
    ]
    n = len(by_family)
    shared = sorted(set(weak) & set(strong))
    return dict(
        weak_families=len(weak),
        strong_families=len(strong),
        shared=len(shared),
        weak_minus_strong=w - s,
        se=math.sqrt(n / (n - 1) * sum(x * x for x in impact)) if n > 1 else None,
        matched=cluster((f, weak[f] - strong[f]) for f in shared),
    )


def summarize(rows):
    measures = collections.defaultdict(list)
    skipped = collections.Counter()
    for r in rows:
        f, searches = r['family'], r['searches']
        if any(
            s['score'] is None or s['depth'] < 1 or s['mate']
            for s in (searches[tier] for tier in ('cheap', 'medium', 'deep'))
        ):
            skipped['nonfinite_teacher'] += 1
            continue
        a, b, d = (probability(searches[tier]['score']) for tier in ('cheap', 'medium', 'deep'))
        measures['deep_error_reduction'].append((f, (a - d) ** 2 - (b - d) ** 2))
        for tier, score in [('cheap', a), ('medium', b)]:
            measures[tier + '_deep_mse'].append((f, (score - d) ** 2))
            measures[tier + '_signed_cp'].append(
                (f, searches[tier]['score'] - searches['deep']['score'])
            )
            measures[tier + '_absolute_cp'].append(
                (f, abs(searches[tier]['score'] - searches['deep']['score']))
            )
            measures[tier + '_depth'].append((f, searches[tier]['depth']))
        measures['deep_depth'].append((f, searches['deep']['depth']))
        if r['result'] is not None:
            y = r['result']
            measures['outcome_error_increase'].append((f, (b - y) ** 2 - (a - y) ** 2))
            measures['calibration_' + ('strong' if r['strong'] else 'weak')].append(
                (f, (d - y) ** 2)
            )
            measures['deep_minus_medium_brier'].append((f, (d - y) ** 2 - (b - y) ** 2))
        else:
            skipped['unfinished'] += 1
        replies = [r['replies'].get(searches[k]['action']) for k in ('weak', 'strong', 'deep')]
        if all(o and o['score'] is not None and o['depth'] > 0 and not o['mate'] for o in replies):
            weak, strong, deep = [probability(-o['score']) for o in replies]
            measures['weak_regret'].append((f, deep - weak))
            measures['strong_regret'].append((f, deep - strong))
            measures['regret_reduction'].append((f, strong - weak))
        else:
            skipped['terminal_claim_or_mate_action'] += 1
    report = {name: cluster(values) for name, values in measures.items()}
    effect, harm = report['deep_error_reduction'], report['outcome_error_increase']
    tier = 32768 if effect['mean'] < effect['se'] or harm['mean'] > harm['se'] else 131072
    return dict(rows=len(rows), skips=dict(skipped), measures=report, selected_teacher=tier)


def decide(store, cfg):
    rows = []
    for i in range(cfg['tasks']):
        raw = gzip.decompress(store.get(f'audit/part-{i}.jsonl.gz'))
        rows.extend(decode(s) for s in raw.splitlines())
    result = summarize(rows)
    assets.put(store, 'audit/decision.json', encode(result))
    return result
