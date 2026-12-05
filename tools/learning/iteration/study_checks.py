"""Descriptive fixed-work choices and paired validation losses for the locked study."""

import torch
from tools.learning import lifecycle, trainer
from tools.learning.bootstrap import convergence, matches, performance, pv_fit
from tools.experiments.gcp import GCSStore
from . import common, diagnostics, fit, supply


def contrasts(deep):
    tier = "deep" if deep else "shallow"
    pairs = [
        ("old-deep-search", "old-shallow-search"),
        ("old-shallow-outcome", "old-shallow-search"),
        ("old-shallow-outcome", "old-control"),
        ("mixed-search", f"old-{tier}-search"),
        ("mixed-outcome", f"old-{tier}-outcome"),
        ("mixed-outcome", "mixed-search"),
        ("old-control", "initial-parent"),
    ]
    if deep:
        pairs.extend(
            [
                ("old-deep-outcome", "old-deep-search"),
                ("old-deep-outcome", "old-shallow-outcome"),
                ("old-deep-outcome", "old-control"),
            ]
        )
    return pairs


def run(store, cfg, work):
    torch.set_num_threads(1)
    if cfg["selection"]["key"] != "study/selection.json":
        raise ValueError("the descriptive study requires the completed panel selection")
    lock = common.fetch(store, cfg["selection"])
    source = common.fetch(store, lock["source"])
    choice = common.fetch(store, source["choice"])
    deep = choice["tier"] == supply.DEEP
    val = common.fetch(store, source["data"]["validation"])
    families = pv_fit.Families([r["cluster"] for r in val])
    views = {
        pop: fit.population(val, pop, label, 0.25)
        for pop, label in [
            ("old", "deep" if deep else "shallow"),
            ("self_play", "selected"),
        ]
    }
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["panel"])[:32]
    cpu = matches.physical_cpus()[0]
    diagnostics.install_baseline(store, work)
    runs = {n: v["run"] for n, v in lock["contenders"].items()}
    ctrl = common.fetch(store, lock["contenders"]["old-control"]["source"])
    runs["initial-parent"] = ctrl["parent"]
    fixed = {}
    losses = {}
    checks = {}
    for name, run in runs.items():
        label = diagnostics.register(store, name, run)
        player = matches.stage_players(store, work, label)[0]
        _, data = lifecycle.read_model_export(
            work, run["model_id"], run["export_id"], lifecycle.store()
        )
        losses[name] = {}
        for pop, (inputs, target, result) in views.items():
            cp = convergence.exported_scores(data, inputs)
            p = trainer._soft_labels(cp.double())
            losses[name][pop] = {
                "mse": families.means((p - target) ** 2),
                "brier": families.means((p - result) ** 2),
            }
        fixed[name] = [performance.bench(player, root, cpu, work) for root in roots]
        if name == lock.get("name"):
            checks = performance.diagnostics(
                GCSStore(common.EVIDENCE), work, "learned-finalist", [player]
            )
    diffs = []
    for arm, base in contrasts(deep):
        report = {}
        for metric in ("mse", "brier"):
            by_pop = {
                pop: losses[arm][pop][metric] - losses[base][pop][metric] for pop in views
            }
            by_pop["equal_population"] = (by_pop["old"] + by_pop["self_play"]) / 2
            report[metric] = {
                pop: supply.estimate(values.tolist())
                for pop, values in by_pop.items()
            }
        diffs.append(
            dict(
                arm=arm,
                base=base,
                fixed_choices_changed=sum(
                    a["move"] != b["move"]
                    for a, b in zip(fixed[arm], fixed[base], strict=True)
                ),
                **report,
            )
        )
    return common.save(
        store,
        "study/diagnostics.json",
        dict(
            selection=cfg["selection"],
            corpus=lock["source"],
            runs=runs,
            fixed=fixed,
            conditions=diffs,
            finalist_blunders_tactics=checks,
        ),
    )
