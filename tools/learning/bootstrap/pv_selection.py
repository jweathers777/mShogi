"""Compare both frozen fine-tunes on the reserved validation histories and lock one export."""

import gzip
import math
import statistics

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from tools.learning import lifecycle
from . import generation, matches, move_panel, performance, pv_data as d


def weighted(pairs):
    groups = {s: [v for source, v in pairs if source == s] for s in ("book", "legal")}
    if min(map(len, groups.values())) < 2:
        raise ValueError("could not estimate source-stratified family uncertainty")
    stats = {
        s: dict(
            n=len(v),
            mean=statistics.mean(v),
            se=statistics.stdev(v) / math.sqrt(len(v)),
        )
        for s, v in groups.items()
    }
    w = 91 / 192
    return dict(
        mean=w * stats["book"]["mean"] + (1 - w) * stats["legal"]["mean"],
        se=math.hypot(w * stats["book"]["se"], (1 - w) * stats["legal"]["se"]),
        effective_n=1
        / (w * w / stats["book"]["n"] + (1 - w) ** 2 / stats["legal"]["n"]),
        by_source=stats,
    )


def choose(fits, panel, observed):
    where = {r["family"]: r["source"] for r in panel}
    if (
        len(where) != 512
        or {r["family"] for r in observed} != set(where)
        or len(observed) != 512
    ):
        raise ValueError("diagnostic family mismatch")
    rows = [r for r in observed if "excluded" not in r]
    metrics, gains, admitted = {}, {}, []
    for name in (d.CANDIDATE, *fits):
        gains[name] = {
            r["family"]: r["judgments"][r["moves"][name]["move"]]["value"] for r in rows
        }
        if name == d.CANDIDATE:
            continue
        change = sum(
            r["moves"][name]["move"] != r["moves"][d.CANDIDATE]["move"] for r in rows
        )
        metrics[name] = dict(
            changed=change,
            comparison=weighted(
                [(where[f], v - gains[d.CANDIDATE][f]) for f, v in gains[name].items()]
            ),
        )
        if change >= 16:
            admitted.append(name)
    selected = None
    between = None
    if len(admitted) == 1:
        selected = admitted[0]
    elif len(admitted) == 2:
        a, b = admitted
        between = weighted([(where[f], v - gains[b][f]) for f, v in gains[a].items()])
        if abs(between["mean"]) <= between["se"]:
            selected = min(
                admitted,
                key=lambda n: (fits[n]["best_loss"], fits[n]["arm"] != "ranking"),
            )
        else:
            selected = a if between["mean"] > 0 else b
    return dict(
        selected=selected,
        arms=metrics,
        direct_first_minus_second=between,
        arm_order=list(fits),
        comparable=len(rows),
        excluded=len(panel) - len(rows),
    )


def select(store, cfg, work):
    # Check and publish both identities before accessing any fixed-work move comparison.
    fits = {}
    for arm in ("ranking", "pointwise"):
        ref = dict(key=f"{d.PREFIX}/fit-{arm}.json", sha256=cfg["fits"][arm])
        fit = decode(d.fetch(store, ref))
        if (
            fit["arm"] != arm
            or fit["end"] not in ("update-limit", "operational-plateau")
            or fit["corpus"] != cfg["corpus"]
        ):
            raise ValueError("unrecognized selected checkpoint")
        fits[fit["name"]] = fit
    lock = d.save(
        store,
        "diagnostic-contenders.json",
        encode(dict(control=d.MODEL, fits=cfg["fits"], corpus=cfg["corpus"])),
    )
    corpus = decode(
        d.fetch(store, dict(key=d.PREFIX + "/corpus.json", sha256=cfg["corpus"]))
    )
    res = decode(
        d.fetch(
            store,
            dict(key=d.PREFIX + "/reservation.json", sha256=corpus["reservation"]),
        )
    )
    panel = decode(gzip.decompress(d.fetch(store, res["panel"])))
    evidence = GCSStore(cfg["evidence"])
    players = {
        name: matches.stage_players(store, work, name) for name in (d.CANDIDATE, *fits)
    }
    original = generation.load_catalog(
        store,
        dict(openings_key="openings-extension.json.gz", openings_sha256=d.ORIGINAL),
    )
    diag = {}
    for name, (player, classic) in players.items():
        expected = d.MODEL if name == d.CANDIDATE else fits[name]["model"]
        if player["model_identity"] != expected:
            raise ValueError("staged candidate differs from selected export")
        diag[name] = dict(
            parity=performance.integer_parity(work, player, original["performance"]),
            blunders=performance.diagnostics(evidence, work, name, [player, classic]),
        )
    observed = move_panel.judge(
        panel, {n: p[0] for n, p in players.items()}, work, evidence
    )
    result = choose(fits, panel, observed)
    source = {r["family"]: r["source"] for r in panel}
    for name in diag:
        details = [
            (source[r["family"]], r["moves"][name]) for r in observed if "moves" in r
        ]
        diag[name]["fixed_work"] = {
            s: dict(
                n=len(group),
                median_nps=statistics.median(r["nps"] for r in group),
                median_depth=statistics.median(r["depth"] for r in group),
            )
            for s in ("book", "legal")
            if (group := [r for k, r in details if k == s])
        }
    result.update(
        contenders=lock,
        diagnostic=res["panel"],
        metrics=diag,
        judgments=d.save(store, "diagnostic-judgments.json.gz", d.packed(observed)),
    )
    if result["selected"]:
        fit = fits[result["selected"]]
        base = decode(store.get("baseline.json"))
        remote = lifecycle.store()
        provenance, _ = lifecycle.read_model_export(
            work, fit["model"], fit["export"], remote
        )
        opt_parent = "b30de19932619ec67fd0bd8f9bea95292ce2c9d7ce5aef034085072b42c43e25"
        previous = lifecycle.read_generation(work, opt_parent, remote)
        if previous["model"]["sha256"] != d.MODEL:
            raise ValueError("optimization parent differs")
        record = dict(
            status="candidate",
            engine_revision=base["engine_revision"],
            parent_generation=base["id"],
            candidate_generation=None,
            model=dict(sha256=fit["model"], export_id=fit["export"]),
            datasets=provenance["training"]["datasets"],
            match=None,
            settings=dict(
                optimization_parent=opt_parent,
                corpus=cfg["corpus"],
                training_id=fit["training_id"],
                checkpoint_step=fit["best_step"],
                diagnostic=lock,
            ),
        )
        result["generation"] = lifecycle.save_generation(work, record, None, remote)
    d.save(store, "selection.json", encode(result))
    return result


def run(store, cfg, work, index):
    if cfg["tasks"] != 1 or index != 0:
        raise ValueError("selection is an ordered single decision")
    if cfg["operation"] == "pv-select":
        return select(store, cfg, work)
    from .pv_openings import reserve

    return reserve(store, cfg)
