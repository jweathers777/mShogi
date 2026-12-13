"""Summaries of the frozen Chu probes and the complete doc-4 development screen."""

import math
import statistics
from collections import Counter, defaultdict

from tools.learning.campaign import estimate


def speed_report(report):
    """Three fresh-table runs per evaluator and root, relative to classical on that root."""
    groups = defaultdict(list)
    for probe in report['rows']:
        for root in probe['roots']:
            groups[probe['name'], root['root']].append(
                dict(
                    root,
                    repeat=probe['repeat'],
                    model_bytes=probe['model_bytes'],
                    peak_rss_kib=probe['peak_rss_kib'],
                )
            )
    medians = {}
    for (name, root), runs in groups.items():
        if sorted(row['repeat'] for row in runs) != [0, 1, 2]:
            raise ValueError(f'incomplete Chu speed probe: {name}/{root}')
        median = {
            key: statistics.median(row[key] for row in runs)
            for key in (
                'nodes_per_second',
                'seconds',
                'depth',
                'model_bytes',
                'peak_rss_kib',
                'incremental_make_eval_undo_ns',
            )
        }
        if all(row['make_refresh_eval_undo_ns'] is not None for row in runs):
            median['make_refresh_eval_undo_ns'] = statistics.median(
                row['make_refresh_eval_undo_ns'] for row in runs
            )
        medians.setdefault(name, {})[root] = median
    for roots in medians.values():
        for root, values in roots.items():
            values['relative_nodes_per_second'] = (
                values['nodes_per_second'] / medians['classical'][root]['nodes_per_second']
            )
    return dict(cpu=report['cpu'], threads=report['threads'], nodes=report['nodes'], models=medians)


def score_bounds(scores):
    """Sharp bounds for the pair mean while retaining the score of any completed game."""
    known = sum(s for s in scores if s is not None)
    return known / 2, (known + scores.count(None)) / 2


def screen_report(games, families):
    """Score only the fixed sample and retain each missing game's contribution to the bounds."""
    if len(families) != 128 or len(set(families)) != 128 or set(games) != {'half', 'full', 'deep'}:
        raise ValueError('the Chu decision needs three fits on 128 common families')
    results, rows, bounds = {}, {}, {}
    for name, runs in games.items():
        ordered = sorted(runs, key=lambda g: (g['number'], g['swapped']))
        expected = [(i, f, swap) for i, f in enumerate(families) for swap in (False, True)]
        if [(g['number'], g['family'], g['swapped']) for g in ordered] != expected:
            raise ValueError(f'{name} has missing, duplicated or misassigned games')
        if len({g['model'] for g in ordered}) != 1:
            raise ValueError(f'{name} mixes candidate models')
        paired, ranges, depths = [], [], defaultdict(Counter)
        stops = Counter()
        for g in ordered:
            if g['score'] not in (0, 0.5, 1, None):
                raise ValueError('unexpected Chu game result')
            if g['score'] is None:
                stops[g['stop']] += 1
            for key, n in g['depth_by_side_phase'].items():
                side, phase, depth = key.rsplit('/', 2)
                depths[f'{side}/{phase}'][int(depth)] += n
        for i, f in enumerate(families):
            scores = [g['score'] for g in ordered[2 * i : 2 * i + 2]]
            ranges.append(score_bounds(scores))
            paired.append(
                dict(
                    i=i,
                    family=f,
                    scores=scores,
                    pair_score=None if None in scores else statistics.mean(scores),
                )
            )
        scores = [r['pair_score'] for r in estimate.scored(paired)]
        variance = statistics.variance(scores) if len(scores) >= 2 else None
        se = math.sqrt(variance / len(scores)) if variance is not None else None
        mean = statistics.mean(scores) if scores else None
        all_scores = [g['score'] for g in ordered]
        results[name] = dict(
            model=ordered[0]['model'],
            pairs=len(scores),
            unscored_pairs=len(paired) - len(scores),
            all_verified_game_wdl=[all_scores.count(s) for s in (1, 0.5, 0)],
            complete_pair_summary=estimate.strength(paired),
            missing_game_causes=dict(stops),
            variance=variance,
            se=se,
            score=mean,
            interval=([mean - estimate.Z95 * se, mean + estimate.Z95 * se] if se is not None else None),
            missing_bounds=[statistics.mean(v) for v in zip(*ranges)],
            depth_by_side_phase={
                k: dict(
                    searches=sum(d.values()),
                    histogram=dict(sorted(d.items())),
                    mean=sum(k * v for k, v in d.items()) / sum(d.values()),
                )
                for k, d in depths.items()
            },
        )
        rows[name], bounds[name] = paired, ranges
    contrasts = {}
    for left, right in [('full', 'half'), ('deep', 'full')]:
        effect = estimate.paired(rows[left], rows[right])
        if effect['pairs'] >= 2:
            m, se = effect['mean'], effect['se']
            effect['interval'] = [m - estimate.Z95 * se, m + estimate.Z95 * se]
        else:
            effect.update(mean=None if effect['pairs'] == 0 else effect['mean'], se=None, interval=None)
        paired_bounds = list(zip(bounds[left], bounds[right], strict=True))
        effect['missing_bounds'] = [
            statistics.mean(a[0] - b[1] for a, b in paired_bounds),
            statistics.mean(a[1] - b[0] for a, b in paired_bounds),
        ]
        contrasts[f'{left}_minus_{right}'] = effect
    scale = contrasts['full_minus_half']
    supplier = contrasts['deep_minus_full']
    return dict(
        candidates=results,
        contrasts=contrasts,
        within_one_se=[
            k for k, r in results.items() if r['se'] is not None and r['score'] + r['se'] >= 0.5
        ],
        shallow_scale_supported=scale['se'] is not None and scale['mean'] > 2 * scale['se'],
        deeper_supplier_supported=supplier['se'] is not None and supplier['mean'] > 2 * supplier['se'],
    )
