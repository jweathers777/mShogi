"""Stage the selected training branches, native diagnostics, and one practical comparison."""

import collections

import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle
from . import (
    calibration,
    convergence as c,
    generation,
    matches,
    move_panel,
    performance,
)


def run(store, cfg, work, evidence):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    previous = generation.load_catalog(store, cfg)
    if len(previous["qualification"]) != 3600 or len(previous["starts"]) != 32768:
        raise ValueError("original frozen reservation is incomplete")
    refs = calibration.checkpoint_refs(store, cfg)
    rows, fit, comparison = calibration.family_states(store, work)
    panel = move_panel.panel_histories(store, rows, comparison, previous)
    exports, aliases = calibration.compare_exports(
        store, work, rows, fit, comparison, refs
    )
    if c.MODEL not in exports:
        raise ValueError("missing frozen epoch-20 comparison")
    players = {}
    diagnostics = {}
    for i, record in exports.items():
        name = record["name"]
        pair = matches.stage_players(store, work, name)
        if pair[0]["model_identity"] != i:
            raise ValueError("staged export differs from the selected model")
        players[i] = pair[0]
        diagnostics[i] = dict(
            parity=performance.integer_parity(work, pair[0], previous["performance"]),
            blunders=performance.diagnostics(evidence, work, name, pair),
        )
    observations = move_panel.judge(panel, players, work, evidence)
    chosen, differences = move_panel.shortlist(exports, observations)
    kinds = collections.Counter()
    for r in observations:
        if "judgments" in r:
            kinds.update(v["kind"] for v in r["judgments"].values())
    result = dict(
        checkpoints=refs,
        calibration_families=digest(encode(fit)),
        comparison_families=digest(encode(comparison)),
        panel=digest(encode(panel)),
        aliases=aliases,
        exports=exports,
        diagnostics=diagnostics,
        comparisons=differences,
        common_histories=sum("excluded" not in r for r in observations),
        exclusions=[r for r in observations if "excluded" in r],
        judgment_counts=dict(kinds),
        chosen=[exports[i]["name"] for i in chosen],
        model_ids=chosen,
    )
    assets.put(store, f"{c.PREFIX}/shortlist.json", encode(result))
    return dict(
        chosen=result["chosen"], models=len(exports), common=result["common_histories"]
    )
