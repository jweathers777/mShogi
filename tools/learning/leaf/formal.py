"""Qualify the locked leaf finalist against F1 with the predeclared ordered SPRT."""

from tools.experiments.core import decode
from tools.experiments.gcp import GCSStore
from tools.learning import lifecycle
from tools.learning.bootstrap import decision, matches
from tools.learning.iteration import common, diagnostics
from . import campaign

SERIES = "msh556leaf-formal"
PARTITION = "qualification"


def bank(store):
    """The unused v1 qualification bank that the leaf reservation protected."""
    reservation = decode(store.get("reservation.json"))
    previous = common.fetch(GCSStore(common.STORE), reservation["previous"])
    return common.fetch(GCSStore(common.STORE), previous["banks"][PARTITION])


def plan(store, cfg, work):
    approved = common.fetch(
        store, dict(key="formal-approval.json", sha256=campaign.FORMAL_APPROVAL)
    )
    if approved != campaign.FORMAL:
        raise ValueError("formal approval changed")
    # Observer and formal_prefix implement exactly this test at the match clock.
    if cfg.get("nodes") or campaign.FORMAL["sprt"] != dict(
        elo0=0, elo1=10, alpha=0.05, beta=0.05, min_pairs=30
    ):
        raise ValueError("formal settings differ from the approved clocked SPRT")
    lock = common.fetch(store, cfg["selection"])
    first = common.fetch(store, cfg["pass"])
    regression = decode(store.get("clocks/classical.json"))
    if (
        cfg["selection"]["sha256"] != campaign.FORMAL["selection"]
        or cfg["pass"]["sha256"] != campaign.FORMAL["development_pass"]
        or lock["status"] != "locked"
        or first["action"] != "pass"
        or regression["selection"] != cfg["selection"]
        or regression["action"] == "clear-regression"
    ):
        raise ValueError("formal qualification was not earned by the locked finalist")
    run = lock["finalist"]
    gen = lifecycle.read_generation(work, lock["generation"], lifecycle.store())
    if (
        gen["parent_generation"] != common.F1
        or gen["status"] != "candidate"
        or gen["model"] != dict(sha256=run["model_id"], export_id=run["export_id"])
    ):
        raise ValueError("locked generation differs from the formal participant")
    rows = bank(store)
    maximum = campaign.FORMAL["maximum"]
    if len(rows) != maximum or len({r["family"] for r in rows}) != maximum:
        raise ValueError("formal bank is not the reserved independent families")
    catalog = {PARTITION: rows}
    ref = common.save(store, "formal/catalog.json.gz", catalog)
    opponent = diagnostics.install_baseline(store, work)
    candidate = diagnostics.register(store, "learned-finalist", run)
    series = dict(
        cfg,
        first=0,
        end=maximum,
        slots=2,
        series=SERIES,
        partition=PARTITION,
        candidate=candidate,
        opponent=opponent,
        openings_key=ref["key"],
        openings_sha256=ref["sha256"],
    )
    return catalog, series, dict(
        maximum=maximum, generation=lock["generation"], model=run["model_id"]
    )


def run(store, cfg, work, index):
    _, series, formal = plan(store, cfg, work)
    evidence = GCSStore(cfg["evidence"])
    return matches.run(store, series, work, index, evidence, formal_plan=formal)


def finish(store, cfg, work):
    catalog, series, formal = plan(store, cfg, work)
    evidence = GCSStore(cfg["evidence"])
    stop = decode(evidence.get(f"matches/{SERIES}/stop.json"))
    reader = dict(series, match_image=cfg["match_image"])
    rows = decision.read_pairs(
        store, evidence, catalog, reader, series["candidate"], 0, stop["prefix"], PARTITION
    )
    result = decision.formal_prefix(rows)
    if any(
        stop[k] != result[k]
        for k in ("decision", "pentanomial", "prefix", "llr", "lower", "upper")
    ):
        raise ValueError("recomputed formal stopping evidence differs")
    if not 1 <= result["prefix"] <= formal["maximum"] or (
        result["decision"] is None and result["prefix"] != formal["maximum"]
    ):
        raise ValueError("no formal boundary before the declared maximum")
    path = f"matches/{SERIES}/{series['candidate']}/"
    keys = [key[len(path) :].split("/") for key in evidence.list(path)]
    observed = {int(p[0]) for p in keys if p[0].isdigit()}
    completed = {int(p[0]) for p in keys if p[0].isdigit() and p[1:] == ["pair.json"]}
    # formal_prefix only sees the stopping prefix; count in-flight pairs here.
    overshoot = sorted(i for i in completed if i >= stop["prefix"])
    result.update(
        maximum=formal["maximum"],
        series=SERIES,
        candidate_generation=formal["generation"],
        overshoot=len(overshoot),
        overshoot_indexes=overshoot,
        partial_indexes=sorted(observed - completed),
        rows=rows,
        settings=reader,
    )
    if result["decision"] == "H1":
        record = lifecycle.read_generation(work, formal["generation"], lifecycle.store())
        qualified = dict(
            record,
            status="qualified",
            candidate_generation=formal["generation"],
            match={k: v for k, v in result.items() if k != "rows"},
        )
        result["qualified_generation"] = lifecycle.save_generation(
            work, qualified, None, lifecycle.store()
        )
    ref = common.save(store, "formal/result.json", result)
    return dict(
        result=ref,
        decision=result["decision"],
        prefix=result["prefix"],
        pentanomial=result["pentanomial"],
        llr=result["llr"],
    )
