"""Run a controlled same-width, equal-update knowledge-source study using immutable paired inputs."""

import array
import torch
from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import lifecycle, network, trainer
from tools.learning.bootstrap import convergence, pv_fit
from . import common, supply, width

SEED = 55620261205
BLOCK = 2048
LIMIT = 16384


def recipes(tier):
    chosen = "deep" if tier == supply.DEEP else "shallow"
    arms = {
        "old-control": ("classical", 0.25, False),
        "old-shallow-search": ("shallow", 0, False),
        "old-deep-search": ("deep", 0, False),
        "old-shallow-outcome": ("shallow", 0.25, False),
        "mixed-search": (chosen, 0, True),
        "mixed-outcome": (chosen, 0.25, True),
    }
    if chosen == "deep":
        arms["old-deep-outcome"] = ("deep", 0.25, False)
    return arms


def tensor(rows):
    x = array.array("h")
    for row in rows:
        pv_fit.append_input(x, row["inputs"])
    return pv_fit.input_tensor(x)


def population(rows, field, teacher, outcome_weight):
    examples = [r[field] for r in rows]
    scores = torch.tensor([r["scores"][teacher] for r in examples], dtype=torch.float32)
    outcomes = torch.tensor([r["outcome"] for r in examples])
    target = (1 - outcome_weight) * trainer._soft_labels(
        scores
    ) + outcome_weight * outcomes
    return tensor(examples), target, outcomes


def anchors(store, refs):
    x, cp, z = array.array("h"), array.array("f"), array.array("f")
    families = []
    for ref in refs:
        for r in common.fetch(store, ref):
            pv_fit.append_input(x, r["inputs"])
            cp.append(r["cp"])
            z.append(r["outcome"])
            families.append(r["cluster"])
    return (
        pv_fit.input_tensor(x),
        0.75 * trainer._soft_labels(torch.frombuffer(cp, dtype=torch.float32))
        + 0.25 * torch.frombuffer(z, dtype=torch.float32),
        pv_fit.Families(families),
    )


def parent(store, cfg, work):
    choice = common.fetch(store, cfg["width"])
    if cfg["width"]["key"] == "clocks/width.json" and choice["action"] == "128":
        native = common.fetch(store, choice["settings"]["native"])
        return 128, native["run"]
    if cfg["width"]["key"] == "width/scalar.json":
        if choice["reason"] != "epoch-ceiling":
            raise ValueError("width decision missing")
    elif cfg["width"]["key"] != "clocks/width.json" or choice["action"] != "64":
        raise ValueError("width decision missing")
    gen = lifecycle.read_generation(work, common.F1, lifecycle.store())
    return 64, dict(
        model_id=common.MODEL,
        export_id=gen["model"]["export_id"],
        training_id=gen["settings"]["training_id"],
        checkpoint_step=gen["settings"]["checkpoint_step"],
    )


def measure(model, views, rows, families):
    raw = network.export(model)
    losses = []
    metrics = {}
    for name, (x, y, z) in views.items():
        cp = convergence.exported_scores(raw, x)
        probability = trainer._soft_labels(cp.double())
        sq = (probability - y) ** 2
        loss = families.means(sq)
        losses.append(loss)
        info = dict(
            mse=float(loss.mean()),
            brier=float(families.means((probability - z) ** 2).mean()),
            min_cp=int(cp.min()),
            max_cp=int(cp.max()),
        )
        for label in ("book", "legal", "early", "middle", "late"):
            mask = torch.tensor(
                [
                    r["source"] == label
                    if label in ("book", "legal")
                    else r[name]["phase"] == label
                    for r in rows
                ]
            )
            if mask.any():
                grouped = pv_fit.Families(
                    [r["cluster"] for r, keep in zip(rows, mask.tolist()) if keep]
                )
                info[label] = float(grouped.means(sq[mask]).mean())
        metrics[name] = info
    return sum(losses) / len(losses), metrics


def run(store, cfg, work, index):
    source = common.fetch(store, cfg["corpus"])
    choice = common.fetch(store, source["choice"])
    arms = recipes(choice["tier"])
    names = (
        ["old-control"]
        if cfg["operation"] == "control-fit"
        else [name for name in arms if name != "old-control"]
    )
    if cfg["tasks"] != len(names):
        raise ValueError("unexpected study population")
    name = names[index]
    teacher, zweight, mixed = arms[name]
    n, parent_run = parent(store, cfg, work)
    control = None
    if name != "old-control":
        control = common.fetch(store, cfg["control"])
        if control["corpus"] != cfg["corpus"] or control["parent"] != parent_run:
            raise ValueError("old-data control differs")
    torch.set_num_threads(2)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    rows = common.fetch(store, source["data"]["train"])
    val = common.fetch(store, source["data"]["validation"])
    tx, ty, _ = population(rows, "old", teacher, zweight)
    sx, sy, _ = population(rows, "self_play", "selected", zweight)
    sampling = pv_fit.Families([r["cluster"] for r in rows])
    ax, ay, af = anchors(store, source["anchors"])
    groups = pv_fit.Families([r["cluster"] for r in val])
    # Each arm monitors the identical population, targets and unchanged actual outcomes.
    selected = "deep" if choice["tier"] == supply.DEEP else "shallow"
    views = {
        k: population(val, k, selected if k == "old" else "selected", 0.25)
        for k in ("old", "self_play")
    }
    remote = lifecycle.store()
    spec = dict(
        config=dict(parent_generation=common.F1, defer_test=True, width=n),
        datasets=[convergence.DATASET, cfg["corpus"]["sha256"]],
        corpus=cfg["corpus"],
        width_decision=cfg["width"],
        parent=parent_run,
        arm=name,
        teacher=teacher,
        outcome_weight=zweight,
        self_play_fraction=0.5 if mixed else 0,
        anchor_fraction=0.5,
        seed=SEED,
        batch_size=512,
        schedule=cfg.get("control", "control-monitored"),
        block=BLOCK,
        limit=LIMIT,
        rate=[0.0003, 0.0001],
        image=cfg["image"],
        implementation=file_hash(__file__),
    )
    identity = digest(encode(spec))
    latest = lifecycle.latest_checkpoint(work, identity, remote)
    model = network.Network(n)
    opt = torch.optim.Adam(model.parameters(), lr=0.0003, foreach=False)
    rng = torch.Generator().manual_seed(SEED)
    if latest:
        _, state = lifecycle.read_checkpoint(work, identity, latest, remote)
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["optimizer"])
        rng.set_state(state["sampling_rng"])
        torch.set_rng_state(state["rng"])
    else:
        _, prior = lifecycle.read_checkpoint(
            work, parent_run["training_id"], parent_run["checkpoint_step"], remote
        )
        model.load_state_dict(prior["model"])
        if digest(network.export(model)) != parent_run["model_id"]:
            raise ValueError("wrong starting weights")
        family, metrics = measure(model, views, val, groups)
        state = dict(
            step=0,
            rate=0.0003,
            weak=0,
            end=None,
            best_loss=None,
            best_step=None,
            reference=family,
            curves=[dict(step=0, mse=float(family.mean()), metrics=metrics)],
        )
    while state["step"] < LIMIT and state["end"] is None:
        block = state["step"] // BLOCK
        lr = control["curves"][block + 1]["rate"] if control else state["rate"]
        for param in opt.param_groups:
            param["lr"] = lr
        for _ in range(BLOCK):
            a = af.sample(256, rng)
            b = sampling.sample(256, rng)
            xx, yy = tx[b], ty[b]
            if mixed:
                xx[128:] = sx[b[128:]]
                yy[128:] = sy[b[128:]]
            trainer.update_batch(
                model, opt, torch.cat([ax[a], xx]), torch.cat([ay[a], yy])
            )
            state["step"] += 1
        family, metrics = measure(model, views, val, groups)
        loss = float(family.mean())
        se, strong = pv_fit.schedule(state, family)
        if control:
            state["end"] = (
                control["reason"] if state["step"] == control["steps"] else None
            )
        if state["step"] == LIMIT and state["end"] is None:
            state["end"] = "update-limit"
        state["curves"].append(
            dict(
                step=state["step"],
                rate=lr,
                mse=loss,
                se=se,
                one_se_improvement=strong,
                metrics=metrics,
            )
        )
        if state["best_loss"] is None or loss < state["best_loss"]:
            state.update(best_loss=loss, best_step=state["step"])
        state.update(
            model=model.state_dict(),
            optimizer=opt.state_dict(),
            sampling_rng=rng.get_state(),
            rng=torch.get_rng_state(),
        )
        lifecycle.save_checkpoint(work, spec, state, remote)
    best = width.export_checkpoint(work, remote, spec, state["best_step"], n)
    fixed_step = control["run"]["checkpoint_step"] if control else state["best_step"]
    matched = width.export_checkpoint(work, remote, spec, fixed_step, n)
    return common.save(
        store,
        "study/fits/" + name + ".json",
        dict(
            name=name,
            run=matched,
            best=best,
            steps=state["step"],
            curves=state["curves"],
            reason=state["end"],
            corpus=cfg["corpus"],
            parent=parent_run,
            recipe=arms[name],
        ),
    )
