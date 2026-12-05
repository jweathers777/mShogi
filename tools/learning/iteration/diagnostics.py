"""Verify the actual selected export with the unchanged native search binary."""

from statistics import median
from tools.experiments.core import decode, encode
from tools.experiments.gcp import GCSStore
from tools.learning import assets, lifecycle
from tools.learning.bootstrap import matches, performance
from . import common


def register(store, name, run):
    assets.put(store, f"fits/{name}.json", encode(dict(name=name, run=run)))
    return name


def install_baseline(store, work):
    baseline = decode(common.original().get("baseline.json"))
    if (baseline["id"], baseline["settings"]["binary_sha256"]) != (
        common.CLASSICAL,
        common.CLASSICAL_BINARY,
    ):
        raise ValueError("unexpected frozen classical engine")
    assets.put(store, "baseline.json", encode(baseline))
    model = lifecycle.read_generation(work, common.F1, lifecycle.store())["model"]
    if model["sha256"] != common.MODEL:
        raise ValueError("wrong F1 export")
    return register(
        store,
        "qualified-f1",
        dict(model_id=model["sha256"], export_id=model["export_id"]),
    )


def width(store, cfg, work):
    if cfg["selection"]["key"] != "width/pointwise.json":
        raise ValueError("expected matched pointwise adaptation")
    result = common.fetch(store, cfg["selection"])
    run = result["run"]
    if run["checkpoint_step"] != 2048:
        raise ValueError("both widths require the matched 2048 updates")
    f1 = install_baseline(store, work)
    name = register(store, "width-128-pointwise", run)
    players = matches.stage_players(store, work, name, f1)
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["width"])[:32]
    cpus = matches.physical_cpus()
    measured = performance.fixed_samples(players, roots, cpus, 2, 0, work)
    out = {}
    for i, (tag, player) in enumerate(zip((name, f1), players, strict=True)):
        checks = performance.diagnostics(GCSStore(common.EVIDENCE), work, tag, [player])
        if checks["positions"] != 146 or len(checks["tactics"]) != 4:
            raise ValueError("missing native tests")
        out[tag] = dict(
            model=player["model_identity"],
            parity=performance.integer_parity(work, player, roots),
            fixed=measured[i],
            median_nps=median(r["nps"] for r in measured[i]),
            median_depth=median(r["depth"] for r in measured[i]),
            **checks,
        )
    return common.save(
        store,
        "width/native.json",
        dict(selection=cfg["selection"], run=run, checks=out),
    )
