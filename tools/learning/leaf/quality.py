"""Family-level reliability and coverage of the actual eligible teacher comparisons."""

from collections import Counter, defaultdict
from statistics import mean
import random

from tools.learning.iteration import supply as old
from . import campaign, supply


def summary(observations):
    """Keep sampled and inverse-probability gap counts, including exact ties."""
    groups = defaultdict(list)
    for family, obs in observations:
        first, second = obs["branches"]
        gap = second["judge"]["score"] - first["judge"]["score"]
        pieces = len(first["judge"]["inputs"][0])
        category = (
            "tie"
            if not gap
            else "1-9"
            if abs(gap) < 10
            else "10-49"
            if abs(gap) < 50
            else "50+"
        )
        kind = "sampled-agreement" if obs["agreement"] else "disagreement"
        phase = "opening" if pieces > 24 else "middle" if pieces > 12 else "late"
        sample = (
            family,
            category,
            gap,
            4 if obs["agreement"] else 1,
            supply.reference(obs),
        )
        for tag in ("all", kind, phase, f"quarter-{obs['quarter']}", "gap-" + category):
            groups[tag].append(sample)
    return {tag: describe(group) for tag, group in groups.items()}


def describe(group):
    sampled = Counter()
    frequency = Counter()
    repeated = defaultdict(list)
    ties = reversed_sign = finite = requested = 0
    for f, band, gap, weight, ref in group:
        sampled[band] += 1
        frequency[band] += weight
        if ref is None:
            continue
        requested += 1
        if not ref:
            continue
        finite += 1
        repeated[f].append(ref)
        ties += int(gap * ref["repeat_gap"] == 0)
        reversed_sign += int(gap * ref["repeat_gap"] < 0)

    def stats(name):
        if not repeated:
            return None
        return old.estimate(
            mean(r[name] for r in values) for values in repeated.values()
        )

    # Cluster bootstrap on the 50+ cp family means, keeping ties as nonagreement.
    direction = []
    for rows in repeated.values():
        strong = [r["agreement"] for r in rows if abs(r["gap"]) >= 50]
        if strong:
            direction.append(mean(strong))
    interval = None
    if len(direction) > 1:
        rng = random.Random(campaign.SEED)
        boot = sorted(
            sum(rng.choices(direction, k=len(direction))) / len(direction)
            for _ in range(2000)
        )
        interval = [boot[49], boot[1949]]
    return dict(
        sampled=dict(sampled),
        frequency=dict(frequency),
        requested=requested,
        finite=finite,
        families=len(repeated),
        ties=ties,
        reversals=reversed_sign,
        bias=stats("bias"),
        absolute=stats("absolute"),
        improvement=stats("improvement"),
        direction=old.estimate(direction) if direction else None,
        bootstrap95=interval,
    )
