"""Calibrate selected native exports and compare them on reserved validation families."""

from array import array
import collections
import math
import statistics
import struct

import numpy as np
import torch

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, lifecycle, network, trainer
from . import convergence as c


def scale_head(data, hundredths):
    _, _, head, bias = network.read_model(data)

    def rounded(x):
        value = x * hundredths
        return (1 if value >= 0 else -1) * ((abs(value) + 50) // 100)

    tail = struct.pack(
        "<" + "h" * len(head) + "i", *(rounded(v) for v in head.tolist()), rounded(bias)
    )
    return data[: -len(tail)] + tail


def calibration_scale(data, inputs, teacher, family_weights):
    # The transformer is shared by all grid points. At most 32 int16 rows enter
    # each lane, so float32 pooling is exact. Float64 represents every possible
    # integer head sum exactly, even when a score will subsequently be clipped.
    rows, bias, _, _ = network.read_model(data)
    rows = torch.cat((rows.float(), torch.zeros(1, rows.shape[1])))
    pieces = inputs.reshape(-1, inputs.shape[-1]).int()
    sums = torch.nn.functional.embedding_bag(pieces, rows, mode="sum")
    lanes = (
        (sums + bias).clamp(0, network.FIRST_SCALE).reshape(len(inputs), -1).double()
    )
    teacher = np.clip(teacher, -1000, 1000)
    candidates, heads, offsets = [], [], []
    for value in range(50, 201):
        try:
            _, _, head, offset = network.read_model(scale_head(data, value))
        except struct.error:
            continue
        candidates.append(value)
        heads.append(head)
        offsets.append(offset)
    totals = lanes @ torch.stack(heads).double().T + torch.tensor(
        offsets, dtype=torch.float64
    )
    cp = totals.sign() * (
        (totals.abs() + network.OUTPUT_SCALE // 2) // network.OUTPUT_SCALE
    )
    error = np.abs(
        cp.clamp(-network.OUTPUT_LIMIT, network.OUTPUT_LIMIT).numpy() - teacher[:, None]
    )
    loss = np.where(error <= 150, error**2 / 2, 150 * (error - 75))
    objective = family_weights @ loss
    return min(zip(objective, [abs(v - 100) for v in candidates], candidates))[2]


def family_states(store, work):
    data = c.protected_lineage(
        work / "datasets",
        c.DATASET,
        ("validation",),
        assets.cloud(network.GAME, network.PROFILE),
    )
    old = {r["family"] for d in data[:-1] for r in d.rows("validation")}
    rows = [r for r in data[-1].rows("validation") if r["family"] not in old]
    families = sorted(
        {r["family"] for r in rows}, key=lambda f: digest(encode(["cv-cal-v1", f]))
    )
    if len(families) != 910 or len(rows) != 31489:
        raise ValueError("suffix-only validation population changed")
    return rows, families[:455], families[455:]


def input_tensor(rows):
    flat = array("h")
    for row in rows:
        for indices in row["inputs"]:
            flat.extend(indices)
            flat.extend([network.FEATURES] * (network.MAX_PIECES - len(indices)))
    return torch.frombuffer(flat, dtype=torch.int16).reshape(
        len(rows), 2, network.MAX_PIECES
    )


def family_metrics(rows, cp):
    families = collections.defaultdict(list)
    by_source = collections.defaultdict(list)
    phases = collections.defaultdict(list)
    for r, score in zip(rows, cp, strict=True):
        prob = 1 / (1 + math.exp(-max(-100, min(100, score * trainer.LOG_ODDS_PER_CP))))
        soft = 1 / (
            1
            + math.exp(-max(-100, min(100, r["teacher_cp"] * trainer.LOG_ODDS_PER_CP)))
        )
        outcome = r["result_to_move"]
        loss = (prob - (0.75 * soft + 0.25 * outcome)) ** 2
        n = len(r["inputs"][0])
        families[r["family"]].append(
            (
                loss,
                (prob - outcome) ** 2,
                abs(score - max(-1000, min(1000, r["teacher_cp"]))),
            )
        )
        by_source[r["game_id"].split("-")[0]].append(loss)
        phases["late" if n <= 12 else "middle" if n <= 24 else "early"].append(loss)
    stats = {
        f: [statistics.mean(values) for values in zip(*v)] for f, v in families.items()
    }
    head = [statistics.mean(v) for v in zip(*stats.values())]
    lo, hi = min(cp), max(cp)
    return (
        {f: v[0] for f, v in stats.items()},
        dict(
            mse=head[0],
            brier=head[1],
            cp_mae=head[2],
            min_cp=lo,
            max_cp=hi,
            observed_endpoints=sum(x in (lo, hi) for x in cp),
            phase={k: statistics.mean(v) for k, v in phases.items()},
            source={k: statistics.mean(v) for k, v in by_source.items()},
        ),
    )


def checkpoint_refs(store, cfg):
    trunk = decode(store.get(f"{c.PREFIX}/trunk.json"))
    if (trunk["reason"], trunk["epoch"], trunk["parent"]) != (
        "fork",
        60,
        {"training_id": c.SOURCE, "step": 16580},
    ):
        raise ValueError("the shared trunk must be complete")
    refs = [("original", dict(training_id=c.SOURCE, step=16580))]
    decisions = {}
    for lane in ("constant", "scheduled"):
        key = cfg.get(lane + "_result", lane)
        if key != lane and not (
            key.startswith(lane + "-through-") and key.rsplit("-", 1)[1].isdigit()
        ):
            raise ValueError("invalid continuation result key")
        report = decode(store.get(f"{c.PREFIX}/{key}.json"))
        if (
            report["lane"] != lane
            or report["parent"] != trunk["last"]
            or report["epoch"] < trunk["epoch"] + 40
            or report["last"]["step"] != 829 * report["epoch"]
        ):
            raise ValueError("incomplete or unrelated matched monitoring branches")
        if report["reason"] == "allocation-limit":
            # A requested job boundary alone is not a training stopping condition.
            stop = decode(store.get(f"{c.PREFIX}/training-budget-stop.json"))
            if (
                not stop.get("cost_forecast")
                or not stop.get("reason")
                or stop.get("last", {}).get(lane) != report["last"]
            ):
                raise ValueError(
                    "allocation boundary has no prior budget-limited decision"
                )
        elif report["reason"] != "plateau":
            raise ValueError("branch has no selection decision")
        best = report["best"]
        allowed = {
            c.SOURCE,
            trunk["last"]["training_id"],
            report["last"]["training_id"],
        }
        if (
            best["training_id"] not in allowed
            or not 16580 <= best["step"] <= report["last"]["step"]
        ):
            raise ValueError("best checkpoint belongs to a different training history")
        refs.append((lane, best))
        decisions[lane] = dict(
            last=report["last"],
            best=best,
            reason=report["reason"],
            report_sha256=digest(encode(report)),
        )
    assets.put(
        store,
        f"{c.PREFIX}/offline-checkpoints.json",
        encode(dict(original=refs[0][1], trunk=trunk["last"], branches=decisions)),
    )
    return refs


def compare_exports(store, work, rows, cal, comparison, refs):
    remote = lifecycle.store()
    cal_set = set(cal)
    fit = [r for r in rows if r["family"] in cal_set]
    comparison_set = set(comparison)
    assessment = [r for r in rows if r["family"] in comparison_set]
    xf, xv = input_tensor(fit), input_tensor(assessment)
    teacher = np.array([r["teacher_cp"] for r in fit])
    counts = collections.Counter(r["family"] for r in fit)
    weights = np.array([1 / counts[r["family"]] for r in fit])
    exports, aliases = {}, {}
    for lane, ref in refs:
        spec, state = lifecycle.read_checkpoint(
            work, ref["training_id"], ref["step"], remote
        )
        if spec["config"]["dataset"] != c.DATASET or not spec["config"]["defer_test"]:
            raise ValueError(
                "offline comparison requires the selected sealed training corpus"
            )
        model = network.make_network(64, "linear")
        model.load_state_dict(state["model"])
        raw = network.export(model)
        if lane == "original" and digest(raw) != c.MODEL:
            raise ValueError("original checkpoint differs from control export")
        scale = calibration_scale(raw, xf, teacher, weights)
        for tag, num in [("raw", 100), ("calibrated", scale)]:
            data = scale_head(raw, num)
            model_id = digest(data)
            label = f"{lane}-{tag}"
            aliases[label] = dict(model=model_id, checkpoint=ref, scale=num / 100)
            if model_id in exports:
                continue
            if model_id == c.MODEL:
                name = "full64-extension"
                fit_run = decode(store.get("fits/" + name + ".json"))["run"]
            else:
                selection = dict(
                    training_id=ref["training_id"],
                    checkpoint_step=ref["step"],
                    scale_hundredths=num,
                    calibration_families=digest(encode(cal)),
                    raw_model_sha256=digest(raw),
                )
                _, export_id = lifecycle.save_model(work, data, spec, selection, remote)
                fit_run = selection | dict(model_id=model_id, export_id=export_id)
                name = "cv-" + model_id[:16]
                assets.put(
                    store,
                    "fits/" + name + ".json",
                    encode(dict(run=fit_run, name=name)),
                )
            scores = c.exported_scores(data, xv).tolist()
            errors, metrics = family_metrics(assessment, scores)
            _, _, head_q, head_bias = network.read_model(data)

            # The output head is linear on clipped integer lanes. These are attainable outer bounds.
            def native_round(v):
                return (1 if v >= 0 else -1) * (
                    (abs(v) + network.OUTPUT_SCALE // 2) // network.OUTPUT_SCALE
                )

            limits = [
                native_round(
                    int(head_q.clamp(max=0).sum()) * network.FIRST_SCALE + head_bias
                ),
                native_round(
                    int(head_q.clamp(min=0).sum()) * network.FIRST_SCALE + head_bias
                ),
            ]
            limits = [
                max(-network.OUTPUT_LIMIT, min(x, network.OUTPUT_LIMIT)) for x in limits
            ]
            metrics.update(
                head_range=limits, head_endpoint_hits=sum(x in limits for x in scores)
            )
            bands = {}
            for low, high in [(0, 100), (101, 300), (301, 700), (701, 100000)]:
                band = [
                    (r["teacher_cp"], p)
                    for r, p in zip(assessment, scores, strict=True)
                    if low <= abs(r["teacher_cp"]) <= high
                ]
                if band:
                    bands[f"{low}-{high}"] = dict(
                        rows=len(band),
                        median_abs_teacher=statistics.median(abs(t) for t, _ in band),
                        median_abs_export=statistics.median(abs(p) for _, p in band),
                        head_endpoint_hits=sum(p in limits for _, p in band),
                    )
            metrics["score_bands"] = bands
            exports[model_id] = dict(
                name=name, run=fit_run, metrics=metrics, family_mse=errors
            )
    return exports, aliases
