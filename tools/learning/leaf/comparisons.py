"""Compare completed fit receipts without inspecting game scores or sealed data."""

import argparse
from collections import defaultdict
from statistics import mean, stdev
from math import sqrt
from tools.experiments.core import digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning.iteration import common
from . import campaign


def delta(a, b, sources=None):
    """Delta is first minus second. Pair within family, not row or tip."""
    by = defaultdict(list)
    for x, y, s in zip(
        a, b, sources if sources is not None else ["all"] * len(a), strict=True
    ):
        by[s].append(x - y)
    if sources is not None and set(by) != {"human", "legal"}:
        raise ValueError("missing monitor source")
    return dict(
        mean=mean(mean(v) for v in by.values()),
        se=sqrt(sum(stdev(v) ** 2 / len(v) for v in by.values())) / len(by),
        families=len(a),
    )


def compare(first, second):
    if any(first[k] != second[k] for k in ("parent", "monitor", "sources", "corpus")):
        raise ValueError("unpaired corpus, parent or monitor")
    p = first["sources"]

    def at(receipt, step):
        return next(c for c in receipt["curves"] if c["step"] == step)

    def contrast(s, t):
        a, b = at(first, s), at(second, t)
        return dict(
            steps=[s, t],
            bce=delta(a["leaf_family"], b["leaf_family"], p),
            child=delta(a["child_family"], b["child_family"], p),
            brier=delta(a["brier_family"], b["brier_family"], p),
            anchor=delta(a["anchor_family"], b["anchor_family"]),
            sampled_pointwise=[v["batch_mean"][1] for v in (a, b)],
            sampled_scalar=[v["batch_mean"][0] for v in (a, b)],
        )

    return dict(
        common={
            str(c["step"]): contrast(c["step"], c["step"])
            for c in first["curves"]
            if 0 < c["step"] <= second["step"]
        },
        selected=contrast(
            first["run"]["checkpoint_step"], second["run"]["checkpoint_step"]
        ),
    )


def stop_expansion(contrast):
    # The approved matched update isolates scale from monitor-based early stopping.
    leaf, anchor = contrast["bce"], contrast["anchor"]
    return (
        leaf["mean"] > leaf["se"]
        and anchor["mean"] > 0.0003
        and anchor["mean"] - 1.959964 * anchor["se"] > 0
    )


def analyze(store, stage):
    references = {}
    fits = {}

    def fit(name):
        if name not in fits:
            key = f"study/fits/{name}.json.gz"
            references[name] = dict(key=key, sha256=digest(store.get(key)))
            fits[name] = common.fetch(store, references[name])
            if fits[name]["name"] != name:
                raise ValueError("fit identity differs")
        return fits[name]

    midpoint = fit("midpoint")
    small = common.fetch(store, midpoint["corpus"])
    matched = small["counts"]["retained"]
    contrasts = {"midpoint_minus_shadow": ("midpoint", "midpoint-shadow")}
    if min(matched["families"], matched["rows"]) >= 1024:
        contrasts.update(
            source=("retained-legacy", "archive-legacy"),
            retained_weight=("retained-leaf", "retained-legacy"),
            placement=("retained-leaf", "retained-child"),
        )
    if stage != "midpoint":
        wide = "broad-leaf" if stage == "expanded" else "midpoint"
        contrasts.update(
            weight=(wide, "broad-legacy"),
            light_minus_equal=("broad-light", wide),
        )
        if stage == "expanded":
            contrasts["breadth"] = (wide, "broad-shadow")
    results = {key: compare(fit(a), fit(b)) for key, (a, b) in contrasts.items()}
    stop = stop_expansion(results["midpoint_minus_shadow"]["common"]["2048"])
    out = dict(
        stage=stage,
        refs=references,
        ordered_arms=contrasts,
        contrasts=results,
        stop_on_midpoint_quality=stop,
        controlling_update=2048,
        training_losses="Sampled every 256 updates in the block ending at each checkpoint",
    )
    ref = common.save(store, "study/contrasts-" + stage + ".json", out)
    for k, c in results.items():
        a = c["common"]["2048"]
        print(
            k,
            *[
                f"{m} {a[m]['mean']:+.7f} ({a[m]['se']:.7f})"
                for m in ("bce", "anchor", "brier")
            ],
        )
    return dict(receipt=ref, stop_on_midpoint_quality=stop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("midpoint", "expanded", "reduced"))
    args = parser.parse_args()
    print(encode(analyze(GCSStore(campaign.STORE), args.stage)).decode(), end="")


if __name__ == "__main__":
    main()
