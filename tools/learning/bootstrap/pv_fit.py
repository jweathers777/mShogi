"""Matched pointwise and pairwise fine-tuning with integer-scored family monitoring."""

import array
import gzip
from collections import defaultdict

import torch
from torch.nn import functional as F

from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import assets, generate, lifecycle, network, trainer
from . import convergence, pv_data as d, pv_labels

PARENT = "1b7dc5fe831915e100c630ab0ac6ab29c66ae3e97ff78240a0ced4e8d72039b7"
ARMS = ("ranking", "pointwise")
BLOCK = 2048
LIMIT = 16384


class Families:
    def __init__(self, names):
        ids = {n: i for i, n in enumerate(sorted(set(names)))}
        self.group = torch.tensor([ids[n] for n in names])
        self.counts = torch.bincount(self.group)
        self.starts = self.counts.cumsum(0) - self.counts
        self.order = torch.argsort(self.group, stable=True)

    def sample(self, size, rng):
        family = torch.randint(len(self.counts), (size,), generator=rng)
        offset = (
            torch.rand(size, generator=rng, dtype=torch.float64) * self.counts[family]
        ).long()
        return self.order[self.starts[family] + offset]

    def means(self, values):
        return convergence.grouped(values, self.group, self.counts)


def append_input(storage, inputs):
    if not 0 < len(inputs[0]) == len(inputs[1]) <= network.MAX_PIECES:
        raise ValueError("invalid native tip features")
    for view in inputs:
        if (
            sorted(set(view)) != list(view)
            or min(view) < 0
            or max(view) >= network.FEATURES
        ):
            raise ValueError("invalid sparse native features")
        storage.extend(view)
        storage.extend([network.FEATURES] * (network.MAX_PIECES - len(view)))


def input_tensor(values):
    return torch.frombuffer(values, dtype=torch.int16).reshape(
        -1, 2, network.MAX_PIECES
    )


def scalar_data(store, res):
    roles = pv_labels.inputs(store, res["aliases"])
    remote = assets.cloud(network.GAME, network.PROFILE)
    source = d.lineage(remote)
    if list(source) != res["sources"]:
        raise ValueError("scalar source lineage differs")
    groups = {
        r: (array.array("h"), array.array("f"), array.array("f"), [])
        for r in (d.TRAIN, d.MONITOR)
    }
    excluded = 0
    for identity, manifest in source.items():
        for row in d.verified_rows(remote, manifest, identity, "train"):
            role = d.data_role(row["family"])
            if role not in groups:
                raise ValueError("nontraining scalar family")
            if roles[generate.input_key(row["inputs"])] != role:
                excluded += 1
                continue
            x, cp, z, fams = groups[role]
            append_input(x, row["inputs"])
            cp.append(row["teacher_cp"])
            z.append(row["result_to_move"])
            fams.append(row["family"])
    out = {}
    for role, (x, cp, z, fs) in groups.items():
        y = 0.75 * trainer._soft_labels(
            torch.frombuffer(cp, dtype=torch.float32)
        ) + 0.25 * torch.frombuffer(z, dtype=torch.float32)
        out[role] = input_tensor(x), y, Families(fs)
    return out, excluded


def pair_data(rows):
    x = array.array("h")
    signs, targets, names = [], [], []
    for row in rows:
        names.append(row["family"])
        sign, target = [], []
        for b in row["branches"]:
            if b["reason"] is not None or b["judge"]["kind"] != "finite":
                raise ValueError("ineligible PV in the fitted corpus")
            append_input(x, b["tip"])
            sign.append(b["sign"])
            target.append(max(-800, min(800, -b["judge"]["child_cp"])))
        signs.append(sign)
        targets.append(target)
    return (
        input_tensor(x).reshape(-1, 2, 2, network.MAX_PIECES),
        torch.tensor(signs),
        torch.tensor(targets, dtype=torch.float32),
        Families(names),
    )


def loss(arm, prediction, target):
    k = trainer.LOG_ODDS_PER_CP
    if arm == "ranking":
        logits = k * (prediction[:, 0] - prediction[:, 1])
        return F.binary_cross_entropy_with_logits(
            logits, trainer._soft_labels(target[:, 0] - target[:, 1]), reduction="none"
        )
    if arm != "pointwise":
        raise ValueError("unknown fitting objective")
    return F.binary_cross_entropy_with_logits(
        k * prediction, trainer._soft_labels(target), reduction="none"
    ).mean(1)


@torch.no_grad()
def measure(model, pair, anchor):
    data = network.export(model)
    px, sign, target, pf = pair
    predictions = convergence.exported_scores(data, px.flatten(0, 1)).reshape(-1, 2)
    losses = pf.means(loss("ranking", predictions * sign, target))
    x, y, families = anchor
    cp = convergence.exported_scores(data, x)
    anchor_mse = families.means((trainer._soft_labels(cp.double()) - y).square())
    rows, bias, head, output_bias = network.read_model(data)
    lower = (
        head.clamp(max=0).sum() * network.FIRST_SCALE + output_bias
    ) / network.OUTPUT_SCALE
    upper = (
        head.clamp(min=0).sum() * network.FIRST_SCALE + output_bias
    ) / network.OUTPUT_SCALE
    return losses, dict(
        pair_loss=float(losses.mean()),
        anchor_mse=float(anchor_mse.mean()),
        anchor_min_cp=int(cp.min()),
        anchor_max_cp=int(cp.max()),
        within_five_cp_of_head_limit=float(
            ((cp <= lower + 5) | (cp >= upper - 5)).double().mean()
        ),
    )


def schedule(state, family):
    improvement = state["reference"] - family
    se = float(improvement.std() / len(family) ** 0.5)
    strong = float(improvement.mean()) > se
    state["weak"] = 0 if strong else state["weak"] + 1
    if strong:
        state["reference"] = family
    if state["weak"] == 2:
        if state["rate"] == 0.0003:
            state.update(rate=0.0001, weak=0, reference=family)
        else:
            state["end"] = "operational-plateau"
    return se, strong


def run(store, cfg, work, index):
    if cfg["tasks"] != 2 or not 0 <= index < 2:
        raise ValueError("matched arms require exactly two tasks")
    decision = pv_labels.checked(store, cfg, "reliability.json")
    if not decision["fit"]:
        raise ValueError("yield/reliability did not authorize fitting")
    corpus = decode(
        d.fetch(store, dict(key=d.PREFIX + "/corpus.json", sha256=decision["corpus"]))
    )
    res = decode(
        d.fetch(
            store,
            dict(key=d.PREFIX + "/reservation.json", sha256=corpus["reservation"]),
        )
    )
    rows = decode(gzip.decompress(d.fetch(store, corpus["pairs_data"])))
    if any(
        r["role"] != d.data_role(r["family"]) or r["role"] == d.PROTECTED for r in rows
    ):
        raise ValueError("pair roles differ from the frozen source")
    pairs = {
        role: pair_data([r for r in rows if r["role"] == role])
        for role in (d.TRAIN, d.MONITOR)
    }
    scalar, excluded = scalar_data(store, res)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(733725)
    remote = lifecycle.store()
    arm = ARMS[index]
    spec = dict(
        arm=arm,
        source=decision["corpus"],
        parent=d.MODEL,
        parent_checkpoint=[PARENT, 31502],
        dataset=convergence.DATASET,
        datasets=res["sources"],
        config=dict(
            dataset=convergence.DATASET,
            parent_generation="33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe",
            defer_test=True,
        ),
        reliability=cfg["input_sha256"],
        seed=733725,
        optimizer="Adam",
        rates=[0.0003, 0.0001],
        limit=LIMIT,
        block=BLOCK,
        auxiliary=0.25,
        pair_batch=64,
        anchor_batch=256,
        implementation=file_hash(__file__),
        image=cfg["image"],
    )
    tid = digest(encode(spec))
    model = network.Network(64)
    opt = torch.optim.Adam(model.parameters(), lr=0.0003, foreach=False)
    latest = lifecycle.latest_checkpoint(work, tid, remote)
    rng = torch.Generator().manual_seed(spec["seed"])
    if latest:
        _, state = lifecycle.read_checkpoint(work, tid, latest, remote)
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["optimizer"])
        rng.set_state(state["sampling_rng"])
        torch.set_rng_state(state["rng"])
    else:
        _, parent = lifecycle.read_checkpoint(work, PARENT, 31502, remote)
        model.load_state_dict(parent["model"])
        if digest(network.export(model)) != d.MODEL:
            raise ValueError("selected parent weights differ from locked export")
        family, metrics = measure(model, pairs[d.MONITOR], scalar[d.MONITOR])
        state = dict(
            step=0,
            rate=0.0003,
            weak=0,
            end=None,
            best_step=None,
            best_loss=None,
            reference=family,
            curves=[dict(step=0, **metrics)],
        )
    train_pointwise_or_ranking(work, remote, spec, state, model, opt, rng, pairs, scalar, arm)
    _, best = lifecycle.read_checkpoint(work, tid, state["best_step"], remote)
    model.load_state_dict(best["model"])
    sel = dict(
        training_id=tid,
        checkpoint_step=state["best_step"],
        metric="held-out-family-quantized-pair-loss",
    )
    model_id, export_id = lifecycle.save_model(
        work, network.export(model), spec, sel, remote
    )
    name = "pv-" + arm + "-" + model_id[:16]
    assets.put(
        store,
        "fits/" + name + ".json",
        encode(dict(name=name, run=sel | dict(model_id=model_id, export_id=export_id))),
    )
    result = dict(
        name=name,
        model=model_id,
        export=export_id,
        arm=arm,
        corpus=decision["corpus"],
        reliability=cfg["input_sha256"],
        training_id=tid,
        last_step=state["step"],
        best_step=state["best_step"],
        best_loss=state["best_loss"],
        end=state["end"],
        curves=state["curves"],
        excluded_scalar=excluded,
        train_pairs=len(pairs[d.TRAIN][0]),
        train_scalar=len(scalar[d.TRAIN][0]),
        monitor_pairs=len(pairs[d.MONITOR][0]),
        monitor_scalar=len(scalar[d.MONITOR][0]),
    )
    d.save(store, "fit-" + arm + ".json", encode(result))
    return result


def train_pointwise_or_ranking(work, remote, spec, state, model, opt, rng, pairs, scalar, arm):
    """Use identical family order, updates and monitoring at either transformer width."""
    sx, sy, sf = scalar[d.TRAIN]
    px, ps, pt, pf = pairs[d.TRAIN]
    while state["step"] < LIMIT and state["end"] is None:
        for group in opt.param_groups:
            group["lr"] = state["rate"]
        a, b = sf.sample(256, rng), pf.sample(64, rng)
        estimated = model(px[b].flatten(0, 1)).reshape(-1, 2) * ps[b]
        objective = (
            trainer._loss(model, sx[a], sy[a]).mean()
            + 0.25 * loss(arm, estimated, pt[b]).mean()
        )
        opt.zero_grad(set_to_none=True)
        objective.backward()
        opt.step()
        model.constrain()
        state["step"] += 1
        if state["step"] % BLOCK == 0:
            family, metrics = measure(model, pairs[d.MONITOR], scalar[d.MONITOR])
            lr = state["rate"]
            se, strong = schedule(state, family)
            state["curves"].append(
                dict(
                    step=state["step"],
                    rate=lr,
                    se=se,
                    one_se_improvement=strong,
                    **metrics
                )
            )
            if state["best_loss"] is None or metrics["pair_loss"] < state["best_loss"]:
                state.update(best_loss=metrics["pair_loss"], best_step=state["step"])
            if state["step"] == LIMIT and state["end"] is None:
                state["end"] = "update-limit"
        if state["step"] % 512 == 0:
            state.update(
                model=model.state_dict(),
                optimizer=opt.state_dict(),
                sampling_rng=rng.get_state(),
                rng=torch.get_rng_state(),
            )
            lifecycle.save_checkpoint(work, spec, state, remote)
