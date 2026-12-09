"""One width comparison and the locked descendant's practical development games."""

import math
from statistics import mean, median, variance
from tools.experiments.core import decode
from tools.experiments.gcp import GCSStore
from tools.learning import lifecycle
from tools.learning.bootstrap import decision, matches
from . import common, diagnostics


def plan(store, cfg, work):
    reservation = common.fetch(store, cfg["reservation"])
    stage = cfg["stage"]
    stages = {
        "width": ("width", 0, 96),
        "first": ("development", 0, 192),
        "second": ("development", 192, 384),
        "classical": ("development", 0, 192),
        "attribution": ("attribution", 0, 96),
    }
    if stage not in stages:
        raise ValueError("this worker only accepts approved development games")
    part, first, end = stages[stage]
    rows = common.fetch(store, reservation["banks"][part])
    catalog = {part: rows}
    catalog_ref = common.save(store, f"clocks/catalog-{part}.json.gz", catalog)
    opponent = diagnostics.install_baseline(store, work)
    if stage == "width":
        native = common.fetch(store, cfg["native"])
        run = common.fetch(store, cfg["selection"])["run"]
        if (
            cfg["selection"]["key"],
            cfg["native"]["key"],
            native["selection"],
            native["run"],
            run["checkpoint_step"],
        ) != ("width/pointwise.json", "width/native.json", cfg["selection"], run, 2048):
            raise ValueError("width clock does not match verified native adaptation")
        name = diagnostics.register(store, "width-128-pointwise", run)
    else:
        lock = common.fetch(store, cfg["selection"])
        if (
            cfg["selection"]["key"] != "study/selection.json"
            or lock["status"] != "locked"
        ):
            raise ValueError("no eligible learned-data finalist")
        run = lock["finalist"]
        gen = lifecycle.read_generation(work, lock["generation"], lifecycle.store())
        if (
            gen["parent_generation"] != common.F1
            or gen["status"] != "candidate"
            or gen["model"] != dict(sha256=run["model_id"], export_id=run["export_id"])
        ):
            raise ValueError(
                "locked candidate generation does not match the clock participant"
            )
        name = diagnostics.register(store, "learned-finalist", run)
        if (
            stage == "second"
            and decode(store.get("clocks/first.json"))["action"] != "continue"
        ):
            raise ValueError("second block was not earned")
        if stage in ("classical", "attribution"):
            screen = common.fetch(store, cfg["pass"])
            if (
                cfg["pass"]["key"] not in ("clocks/first.json", "clocks/second.json")
                or screen["action"] != "pass"
                or screen["selection"] != cfg["selection"]
            ):
                raise ValueError("regression requires a passing locked finalist")
            opponent = (
                "classical"
                if stage == "classical"
                else diagnostics.register(
                    store,
                    lock.get("control_name", "matched-old-control"),
                    lock["control"],
                )
            )
    if stage == "classical":
        primary = decode(store.get("clocks/first.json"))
        if primary["selection"] != cfg["selection"]:
            raise ValueError("wrong common family bank")
        by_id = {
            r["id"]: r
            for r in rows + common.fetch(store, reservation["banks"]["spares"])
        }
        rows[:192] = [by_id[r["opening"]] for r in primary["rows"]]
        catalog_ref = common.save(
            store, "clocks/catalog-common-classical.json.gz", catalog
        )
    return catalog, dict(
        cfg,
        first=first,
        end=end,
        slots=2,
        study_telemetry=True,
        series=cfg.get("series_prefix", "msh556-") + stage,
        partition=part,
        candidate=name,
        opponent=opponent,
        openings_key=catalog_ref["key"],
        openings_sha256=catalog_ref["sha256"],
    )


def substitutions(store, cfg, series, catalog, rows):
    """Choose replacement families by stage and within-source order only."""
    missing = [r for r in rows if r["pair_score"] is None]
    res = common.fetch(store, cfg["reservation"])
    spares = common.fetch(store, res["banks"]["spares"])
    stage = cfg["stage"]
    number = ["width", "first", "second", "classical", "attribution"].index(stage)
    pools = {
        s: iter([r for r in spares if r["id"].startswith(s + "-")][number::5])
        for s in ("human", "legal")
    }
    replacement = []
    for r in missing:
        spare = next(pools[r["opening"].split("-")[0]], None)
        if spare is None:
            raise ValueError("reserved same-source spare supply exhausted")
        replacement.append(spare)
    if not replacement:
        raise ValueError("no technical replacement is due")
    p = series["partition"]
    cat = {p: replacement}
    ref = common.save(store, "clocks/replacements-" + stage + ".json.gz", cat)
    return (
        cat,
        dict(
            series,
            first=0,
            end=len(replacement),
            series=series["series"] + "-spares",
            openings_key=ref["key"],
            openings_sha256=ref["sha256"],
        ),
        missing,
    )


def read(store, evidence, cfg, series, catalog):
    reader = dict(series, match_image=cfg["match_image"])
    return decision.read_pairs(
        store,
        evidence,
        catalog,
        reader,
        series["candidate"],
        series["first"],
        series["end"],
        series["partition"],
    )


def telemetry(rows):
    by_player = []
    for p in (0, 1):
        observations = [
            x for r in rows for game in r["game_work"] for x in game["players"][p]
        ]
        by_player.append(
            dict(
                searches=len(observations),
                nodes=sum(x[1] for x in observations),
                median_depth=median(x[0] for x in observations)
                if observations
                else None,
                flags=sum(
                    bool(game["flag"] and game["score"] == p)
                    for r in rows
                    for game in r["game_work"]
                ),
            )
        )
    return by_player


def summarize(store, cfg, work):
    catalog, series = plan(store, cfg, work)
    stage = cfg["stage"]
    evidence = GCSStore(cfg.get("evidence", common.EVIDENCE))
    reader_cfg = dict(series, match_image=cfg["match_image"])
    rows = decision.read_pairs(
        store,
        evidence,
        catalog,
        reader_cfg,
        series["candidate"],
        series["first"],
        series["end"],
        series["partition"],
    )
    if any(r["pair_score"] is None for r in rows):
        cat, spare_series, missing = substitutions(store, cfg, series, catalog, rows)
        spares = read(store, evidence, cfg, spare_series, cat)
        if any(r["pair_score"] is None for r in spares):
            raise ValueError("unscored replacement requires technical review")
        by_index = {
            r["i"]: dict(v, replaces=r["opening"], i=r["i"])
            for r, v in zip(missing, spares, strict=True)
        }
        rows = [by_index.get(r["i"], r) for r in rows]
    if stage == "second":
        before = decode(store.get("clocks/first.json"))
        if before["selection"] != cfg["selection"] or before["action"] != "continue":
            raise ValueError("first block lock changed")
        rows = before["rows"] + rows
    strata = {
        s: [r for r in rows if r["opening"].startswith(s + "-")]
        for s in ["human", "legal"]
    }
    if len({r["family"] for r in rows}) != len(rows) or any(
        len(v) * 2 != len(rows) for v in strata.values()
    ):
        raise ValueError("dependent families or unequal weights")
    scores = {s: [r["pair_score"] for r in v] for s, v in strata.items()}
    score = sum(mean(a) for a in scores.values()) / 2
    se = math.sqrt(sum(variance(a) / len(a) for a in scores.values()) / 4)
    if stage == "width":
        action = "128" if score > 0.5 + se else "64"
    elif stage == "first":
        action = "pass" if score >= 0.53 else "stop" if score <= 0.49 else "continue"
    elif stage == "second":
        action = "pass" if score >= 0.5144 else "stop"
    else:
        action = "clear-regression" if score + 1.959964 * se < 0.5 else "measured"
    ref = common.save(
        store,
        f"clocks/{stage}.json",
        dict(
            action=action,
            score=score,
            se=se,
            interval=[score - 1.959964 * se, score + 1.959964 * se],
            selection=cfg["selection"],
            overall=decision.strength(rows),
            sources={
                s: dict(decision.strength(a), engines=telemetry(a))
                for s, a in strata.items()
            },
            rows=rows,
            settings=reader_cfg,
        ),
    )
    return dict(result=ref, action=action, score=score, se=se)


def run(store, cfg, work, index):
    cat, series = plan(store, cfg, work)
    if cfg.get("replacements"):
        parents = read(
            store, GCSStore(cfg.get("evidence", common.EVIDENCE)), cfg, series, cat
        )
        _, series, _ = substitutions(store, cfg, series, cat, parents)
    return matches.run(
        store, series, work, index, GCSStore(cfg.get("evidence", common.EVIDENCE))
    )
