"""Select at most one learned descendant using the independent equal-time move panel."""

from concurrent.futures import ThreadPoolExecutor
from math import hypot
import os
from statistics import mean
import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import lifecycle, network
from tools.learning.bootstrap import catalog, matches, performance
from tools.strength import workflow
from . import common, diagnostics, fit, supply


def judge(op, move, model):
    import mshogi_learning as native

    root = dict(moves=op["moves"] + [move])
    terminal = workflow.position(catalog.TOOLS, root)["score_first_twice"]
    if terminal is not None:
        score = terminal / 2
        value = score if len(op["moves"]) % 2 == 0 else 1 - score
        return dict(kind="terminal", f1=value, classical=value)
    queries = [(root, 24, supply.DEEP)]
    (a,) = native.judge_roots(queries, model, common.MODEL)
    (b,) = native.judge_classical_roots(queries)
    out = {"kind": "searched"}
    for key, j in (("f1", a), ("classical", b)):
        if j["kind"] == "claim":
            v = 0.5
        elif j["kind"] == "move" and j["depth"] > 0 and j["score"] is not None:
            v = float(j["score"] < 0) if j["mate"] else supply.probability(-j["score"])
        else:
            raise ValueError("invalid native successor judgment")
        j.pop("inputs")
        out[key] = v
        out[key + "_search"] = j
    return out


def contenders(store, cfg, work):
    original = common.fetch(store, cfg["corpus"])
    choice = common.fetch(store, original["choice"])
    n, parent = fit.parent(store, cfg, work)
    contenders = {}
    for name in fit.recipes(choice["tier"]):
        raw = store.get("study/fits/" + name + ".json")
        result = decode(raw)
        if (
            result["corpus"] != cfg["corpus"]
            or result["parent"] != parent
            or result["name"] != name
        ):
            raise ValueError("unaligned study checkpoint")
        run = result["run"]
        spec, weights = lifecycle.read_checkpoint(
            work, run["training_id"], run["checkpoint_step"], lifecycle.store()
        )
        model = network.Network(n)
        model.load_state_dict(weights["model"])
        if digest(network.export(model)) != run["model_id"] or spec["arm"] != name:
            raise ValueError("study export failed to reproduce")
        contenders[name] = dict(
            run=run,
            source=dict(key="study/fits/" + name + ".json", sha256=digest(raw)),
            recipe=result["recipe"],
            brier=mean(
                next(
                    c for c in result["curves"] if c["step"] == run["checkpoint_step"]
                )["metrics"][pop]["brier"]
                for pop in ("old", "self_play")
            ),
        )
    if len({v["run"]["checkpoint_step"] for v in contenders.values()}) != 1:
        raise ValueError("unequal updates")
    return contenders


def collect(store, cfg, work, index, *, locked=None):
    torch.set_num_threads(1)
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["panel"])
    if len(roots) != 256:
        raise ValueError("incomplete move panel")
    arms = locked if locked is not None else contenders(store, cfg, work)
    f1 = diagnostics.install_baseline(store, work)
    players = {}
    for name, arm in arms.items():
        p = diagnostics.register(store, name, arm["run"])
        players[name] = matches.stage_players(store, work, p, f1)[0]
    supplier = common.model_bytes(work)
    cpus = matches.physical_cpus()
    signature = digest(
        encode(
            [
                cfg["corpus"],
                res["banks"]["panel"],
                arms,
                1000,
                24,
                supply.DEEP,
                cfg["image"],
            ]
        )
    )

    # All exports work on every root, on one isolated physical core in hash order.
    def lane(slot):
        os.sched_setaffinity(0, {cpus[slot]})
        for i in range(index * 2 + slot, 256, 2 * cfg["tasks"]):
            root = roots[i]
            key = f"study/panel/{i:03}.json.gz"
            if store.exists(key):
                import gzip

                saved = decode(gzip.decompress(store.get(key)))
                if saved["signature"] != signature:
                    raise ValueError("panel source changed")
                continue
            seen = {}
            moves = {}
            for name in sorted(
                arms, key=lambda n: common.rank("move-order", root["family"], n)
            ):
                player = players[name]
                identity = player["model_identity"]
                if identity not in seen:
                    auto = dict(
                        player,
                        options=player["options"]
                        + [dict(name="ClaimPolicy", value="auto")],
                    )
                    seen[identity] = performance.bench(
                        auto, root, cpus[slot], work, "movetime 1000"
                    )
                moves[name] = seen[identity]
            choices = {r["move"] for r in moves.values()}
            if "0000" in choices:
                raise ValueError("missing move in fresh panel")
            judgments = (
                {m: judge(root, m, supplier) for m in choices}
                if len(choices) > 1
                else {
                    next(iter(choices)): dict(kind="agreement", f1=0.5, classical=0.5)
                }
            )
            common.save(
                store,
                key,
                dict(
                    signature=signature,
                    index=i,
                    family=root["family"],
                    opening=root["id"],
                    moves=moves,
                    judgments=judgments,
                ),
            )

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lane, (0, 1)))
    return dict(task=index, signature=signature)


def stratified(rows):
    groups = {
        s: supply.estimate(v for src, v in rows if src == s) for s in ("human", "legal")
    }
    a, b = groups.values()
    return dict(
        mean=(a["mean"] + b["mean"]) / 2, se=hypot(a["se"], b["se"]) / 2, sources=groups
    )


def select(store, cfg, work):
    import gzip

    arms = contenders(store, cfg, work)
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["panel"])
    rows = [
        decode(gzip.decompress(store.get(f"study/panel/{i:03}.json.gz")))
        for i in range(256)
    ]
    expected = digest(
        encode(
            [
                cfg["corpus"],
                res["banks"]["panel"],
                arms,
                1000,
                24,
                supply.DEEP,
                cfg["panel_image"],
            ]
        )
    )
    if any(
        (r["opening"], r["family"], r["signature"]) != (o["id"], o["family"], expected)
        for r, o in zip(rows, roots, strict=True)
    ):
        raise ValueError("invalid move panel inputs")
    diagnostics.install_baseline(store, work)
    control = "old-control"

    def difference(a, b, key):
        return stratified(
            [
                (
                    r["opening"].split("-")[0],
                    r["judgments"][r["moves"][a]["move"]][key]
                    - r["judgments"][r["moves"][b]["move"]][key],
                )
                for r in rows
            ]
        )

    metrics = {}
    for a, item in arms.items():
        p = diagnostics.register(store, a, item["run"])
        player = matches.stage_players(store, work, p)[0]
        try:
            parity = performance.integer_parity(work, player, roots[:32])
        except ValueError as exc:
            if a == control:
                raise
            parity = dict(failed=str(exc))

        changed = sum(
            r["moves"][a]["move"] != r["moves"][control]["move"] for r in rows
        )
        metrics[a] = dict(
            changed=changed,
            parity=parity,
            learned=difference(a, control, "f1"),
            classical=difference(a, control, "classical"),
            brier=item["brier"],
        )
    possible = [
        n
        for n in arms
        if n != control
        and "failed" not in metrics[n]["parity"]
        and metrics[n]["changed"] >= 8
    ]
    lock = dict(
        status="unchanged",
        metrics=metrics,
        contenders=arms,
        control=arms[control]["run"],
        source=cfg["corpus"],
        reference=control,
    )
    if possible:
        best = max(possible, key=lambda n: metrics[n]["learned"]["mean"])
        near = [
            n for n in possible if (d := difference(best, n, "f1"))["mean"] <= d["se"]
        ]
        chosen = min(
            near,
            key=lambda n: (
                arms[n]["recipe"][2],
                arms[n]["recipe"][0] == "deep",
                metrics[n]["brier"],
                n,
            ),
        )
        lock.update(
            status="locked",
            name=chosen,
            finalist=arms[chosen]["run"],
            best=best,
            within_se=near,
        )
        run = lock["finalist"]
        remote = lifecycle.store()
        provenance, _ = lifecycle.read_model_export(
            work, run["model_id"], run["export_id"], remote
        )
        f1 = lifecycle.read_generation(work, common.F1, remote)
        record = dict(
            status="candidate",
            engine_revision=f1["engine_revision"],
            parent_generation=common.F1,
            candidate_generation=None,
            model=dict(sha256=run["model_id"], export_id=run["export_id"]),
            datasets=provenance["training"]["datasets"],
            match=None,
            settings=dict(
                source=common.STORE,
                corpus=cfg["corpus"],
                panel=expected,
                selection=chosen,
                training_id=run["training_id"],
                checkpoint_step=run["checkpoint_step"],
                optimization_parent=provenance["training"]["parent"],
                study_image=cfg["panel_image"],
            ),
        )
        lock["generation"] = lifecycle.save_generation(work, record, None, remote)
        if lifecycle.read_generation(work, lock["generation"], remote) != record:
            raise ValueError("candidate record failed readback")
    return common.save(store, "study/selection.json", lock)
