"""Match the recorded width-64 training schedule and pointwise adaptation at width 128."""

import torch
from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import assets, lifecycle, network, trainer
from tools.learning.bootstrap import convergence as cv, pv_data, pv_fit
from . import common

PARENT = "e08e1a4a7c241cd33e112e86fbdf5b5bcd3c5a2f2d8094726db665262d3f6a76"
EXPORT = "a31a8039e97ce8a62197e43d0e0079a0af76dadaff816172421f3b98f10ce82f"


def export_checkpoint(work, remote, spec, step, width):
    training_id = digest(encode(spec))
    checked, state = lifecycle.read_checkpoint(work, training_id, step, remote)
    if checked != spec:
        raise ValueError("checkpoint specification changed")
    model = network.Network(width)
    model.load_state_dict(state["model"])
    sel = dict(training_id=training_id, checkpoint_step=step)
    sha, exp = lifecycle.save_model(work, network.export(model), spec, sel, remote)
    return dict(model_id=sha, export_id=exp, **sel)


def scalar(store, cfg, work):
    reservation = common.fetch(store, cfg["reservation"])
    if (
        reservation["sizes"]["qualification"] != 3200
        or reservation["sizes"]["test"] != 256
    ):
        raise ValueError("opening reservations incomplete")
    torch.set_num_threads(2)
    torch.manual_seed(555)
    torch.use_deterministic_algorithms(True)
    remote = lifecycle.store()
    ds = assets.cloud(network.GAME, network.PROFILE)
    data = cv.protected_lineage(work / "datasets", cv.DATASET, ("train",), ds)
    val = cv.protected_lineage(work / "datasets", cv.MONITOR, ("validation",), ds)
    config = trainer.configuration(
        dict(
            dataset=cv.DATASET,
            validation_dataset=cv.MONITOR,
            width=128,
            seed=555,
            threads=2,
            batch_size=1024,
            epochs=220,
            outcome_weight=0.25,
            learning_rate=0.001,
            topology="linear",
            parent_generation=common.CLASSICAL,
            defer_test=True,
            initialize_from=dict(training_id=PARENT, step=7940),
        )
    )
    spec = trainer.training_spec(config, data) | dict(
        schedule="width-128-expanded-v1",
        implementation=file_hash(__file__),
        reservation=cfg["reservation"],
        image=cfg["image"],
    )
    identity = digest(encode(spec))
    latest = lifecycle.latest_checkpoint(work, identity, remote)
    train = trainer.load_split(data, "train", 0.25)
    monitor = cv.Monitor(val, 0.25)
    if (len(train[1]), len(monitor.inputs), len(monitor.counts)) != (
        848713,
        45618,
        1024,
    ):
        raise ValueError("changed training or validation population")
    if latest:
        _, state = lifecycle.read_checkpoint(work, identity, latest, remote)
        model, opt = cv.restore(config, state)
    else:
        original, parent = lifecycle.read_checkpoint(work, PARENT, 7940, remote)
        model = network.Network(128)
        model.load_state_dict(parent["model"])
        if (
            original["config"]["dataset"] != cv.MONITOR
            or digest(network.export(model)) != EXPORT
        ):
            raise ValueError("wrong smaller-corpus checkpoint")
        opt = torch.optim.Adam(model.parameters(), lr=0.001, foreach=False)
        state = dict(
            step=0,
            epoch=0,
            offset=0,
            best_step=0,
            best_mse=1.0,
            curves=[],
            stop=None,
            schedule=dict(rate=0.001, weak=0, blocks=0, position=0, done=None),
        )
    while state["epoch"] < 220 and state["stop"] is None:
        rate = state["schedule"]["rate"]
        loss = cv.train_epoch(config, state, model, opt, train, rate)
        family, metrics = monitor.evaluate(model)
        epoch = state["epoch"]
        block = None
        # First 20 are the explicit expansion. Epochs 21–60 reproduce the shared trunk.
        if epoch > 20:
            block = cv.advance(
                "trunk" if epoch <= 60 else "scheduled", state["schedule"], family
            )
        if epoch == 60:
            state["schedule"] = dict(
                rate=cv.RATES[0], weak=0, blocks=0, position=0, done=None
            )
        elif state["schedule"]["done"] == "plateau":
            state["stop"] = "plateau"
        if epoch == 220 and state["stop"] is None:
            state["stop"] = "epoch-ceiling"
        state["curves"].append(
            dict(
                epoch=epoch,
                step=state["step"],
                rate=rate,
                train_mse=loss,
                block=block,
                **metrics,
            )
        )
        if metrics["mse"] < state["best_mse"]:
            state.update(best_step=state["step"], best_mse=metrics["mse"])
        lifecycle.save_checkpoint(work, spec, state, remote)
        if epoch % 20 == 0:
            print(encode(state["curves"][-1]).decode(), flush=True)
    best = export_checkpoint(work, remote, spec, state["best_step"], 128)
    return common.save(
        store,
        "width/scalar.json",
        dict(
            run=best,
            epoch=state["epoch"],
            reason=state["stop"],
            best_mse=state["best_mse"],
            curves=state["curves"],
            parent=PARENT,
            rows=len(train[1]),
            families=len(monitor.counts),
        ),
    )


def pointwise(store, cfg, work):
    scalar_result = common.fetch(store, cfg["scalar"])
    if scalar_result["reason"] != "plateau":
        raise ValueError("the wider scalar candidate has not converged")
    old = common.original()
    corpus = decode(old.get(pv_data.PREFIX + "/corpus.json"))
    res = decode(old.get(pv_data.PREFIX + "/reservation.json"))
    rows = common.fetch(old, corpus["pairs_data"])
    scalar_data, _ = pv_fit.scalar_data(old, res)
    pairs = {
        role: pv_fit.pair_data([r for r in rows if r["role"] == role])
        for role in [pv_data.TRAIN, pv_data.MONITOR]
    }
    if [len(pairs[role][0]) for role in [pv_data.TRAIN, pv_data.MONITOR]] != [
        7397,
        795,
    ]:
        raise ValueError("historical pointwise samples changed")
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(733725)
    parent = scalar_result["run"]
    remote = lifecycle.store()
    spec = dict(
        arm="pointwise",
        parent=parent["model_id"],
        parent_checkpoint=[parent["training_id"], parent["checkpoint_step"]],
        config=dict(
            dataset=cv.DATASET, parent_generation=common.CLASSICAL, defer_test=True
        ),
        datasets=res["sources"],
        source=digest(encode(corpus)),
        seed=733725,
        optimizer="Adam",
        rates=[0.0003, 0.0001],
        limit=pv_fit.LIMIT,
        block=pv_fit.BLOCK,
        auxiliary=0.25,
        pair_batch=64,
        anchor_batch=256,
        implementation=file_hash(__file__),
        image=cfg["image"],
    )
    identity = digest(encode(spec))
    latest = lifecycle.latest_checkpoint(work, identity, remote)
    model = network.Network(128)
    opt = torch.optim.Adam(model.parameters(), lr=0.0003, foreach=False)
    rng = torch.Generator().manual_seed(spec["seed"])
    if latest:
        _, state = lifecycle.read_checkpoint(work, identity, latest, remote)
        model.load_state_dict(state["model"])
        opt.load_state_dict(state["optimizer"])
        rng.set_state(state["sampling_rng"])
        torch.set_rng_state(state["rng"])
    else:
        _, prior = lifecycle.read_checkpoint(
            work, parent["training_id"], parent["checkpoint_step"], remote
        )
        model.load_state_dict(prior["model"])
        if digest(network.export(model)) != parent["model_id"]:
            raise ValueError("wrong width adaptation parent")
        family, metrics = pv_fit.measure(
            model, pairs[pv_data.MONITOR], scalar_data[pv_data.MONITOR]
        )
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
    pv_fit.train_pointwise_or_ranking(
        work, remote, spec, state, model, opt, rng, pairs, scalar_data, "pointwise"
    )
    fixed = export_checkpoint(work, remote, spec, pv_fit.BLOCK, 128)
    best = export_checkpoint(work, remote, spec, state["best_step"], 128)
    return common.save(
        store,
        "width/pointwise.json",
        dict(
            run=fixed,
            best=best,
            curves=state["curves"],
            reason=state["end"],
            completed=state["step"],
            parent=parent,
        ),
    )
