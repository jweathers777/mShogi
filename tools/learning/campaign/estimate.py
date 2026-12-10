"""Estimators over paired-game rows.

A row is one opening family played twice with swapped colors:
`dict(i, opening, family, scores, pair_score)`. `pair_score` is None when a
game of the pair is unscored. A row may name its opening `source`; older
rows carry it as the first part of the opening ID (`human-`, `legal-`,
`book-`).
"""

import math
import statistics

from tools.strength import stats

Z95 = 1.959964
SPRT = dict(elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30)


def source(row):
    return row.get('source') or row['opening'].split('-', 1)[0]


def scored(rows):
    return [r for r in rows if r['pair_score'] is not None]


def strength(rows):
    """Pentanomial counts, game results and the Elo estimate of scored pairs."""
    admitted = scored(rows)
    counts = stats.pentanomial([r['pair_score'] for r in admitted])
    games = [v for r in admitted for v in r['scores']]
    return dict(
        pentanomial=counts,
        wdl=[games.count(1), games.count(0.5), games.count(0)],
        unscored_pairs=len(rows) - len(admitted),
        **stats.estimate(counts),
    )


def by_source(rows):
    groups = {}
    for row in rows:
        groups.setdefault(source(row), []).append(row)
    return dict(sorted(groups.items()))


def stratified(rows, sources=None, *, balanced=True):
    """Equal-weight mean of the source means, and its standard error.

    With `balanced`, every source must have the same number of rows and every
    family must occur once. This is the estimator of the development clocks.
    """
    groups = by_source(rows)
    if sources is not None:
        groups = {s: groups.get(s, []) for s in sources}
    if balanced and (len({r['family'] for r in rows}) != len(rows)
                     or len({len(v) for v in groups.values()}) != 1
                     or sum(map(len, groups.values())) != len(rows)):
        raise ValueError('dependent families or unequal source weights')
    scores = {s: [r['pair_score'] for r in scored(v)] for s, v in groups.items()}
    k = len(scores)
    score = sum(map(statistics.mean, scores.values())) / k
    se = math.sqrt(sum(statistics.variance(a) / len(a) for a in scores.values()) / k**2)
    return dict(score=score, se=se, interval=[score - Z95 * se, score + Z95 * se])


def paired(left, right):
    """Mean and standard error of `left - right` over pairs both scored.

    Both lists hold the rows of the same families in the same order.
    """
    common = [(a['pair_score'], b['pair_score']) for a, b in zip(left, right, strict=True)
              if a['pair_score'] is not None and b['pair_score'] is not None]
    if any(a['family'] != b['family'] for a, b in zip(left, right, strict=True)):
        raise ValueError('paired rows belong to different families')
    diff = [a - b for a, b in common]
    if len(diff) < 2:
        return dict(pairs=len(diff), mean=statistics.fmean(diff) if diff else 0.0, se=math.inf)
    return dict(pairs=len(diff), mean=statistics.mean(diff),
                se=statistics.stdev(diff) / math.sqrt(len(diff)))


def sprt_status(counts, sprt=SPRT):
    return stats.Sprt(**sprt).status(counts)


def ordered_sprt(rows, sprt=SPRT):
    """Apply the SPRT to the rows in order and stop at the first boundary."""
    test = stats.Sprt(**sprt)
    counts = [0] * 5
    status = test.status(counts)
    prefix = []
    for row in rows:
        prefix.append(row)
        if row['pair_score'] is None:
            continue
        counts[stats.pentanomial([row['pair_score']]).index(1)] += 1
        status = test.status(counts)
        if status['decision'] is not None:
            break
    return dict(prefix=len(prefix), overshoot=len(rows) - len(prefix), **status, **strength(prefix))
