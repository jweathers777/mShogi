"""Fit and select F1 leaf descendants under the approved finite comparison."""

import math
from collections import defaultdict
from statistics import mean, median, stdev

import torch
from tools.experiments.core import digest, encode, file_hash
from tools.experiments.gcp import GCSStore
from tools.learning import assets, lifecycle, network, trainer
from tools.learning.bootstrap import convergence as cv, pv_fit, matches, performance
from tools.learning.iteration import (
    common,
    fit as iteration,
    diagnostics,
    panel as moves,
    supply as old_supply,
    width,
)
from . import campaign, openings

RECIPES = {
    "archive-legacy": ("archived", 0.25, False),
    "retained-legacy": ("retained", 0.25, False),
    "retained-leaf": ("retained", 1.0, False),
    "retained-child": ("retained", 1.0, True),
    "midpoint": ("broad", 1.0, False),
    "midpoint-shadow": ("shadow", 1.0, False),
    "broad-legacy": ("broad", 0.25, False),
    "broad-leaf": ("broad", 1.0, False),
    "broad-light": ("broad", 3.0, False),
    "broad-shadow": ("shadow", 1.0, False),
}
STEPS = (512, 1024, 2048, 4096, 8192, 12288, 16384)


def describe(values, sources):
    strata = {}
    for src in ("human", "legal"):
        group = [x for x, s in zip(values, sources, strict=True) if s == src]
        strata[src] = dict(
            n=len(group), mean=mean(group), se=stdev(group) / math.sqrt(len(group))
        )
    return dict(
        mean=mean(v["mean"] for v in strata.values()),
        se=math.hypot(*(v["se"] for v in strata.values())) / 2,
        sources=strata,
    )


def paired(first, second, sources):
    return describe([a - b for a, b in zip(first, second, strict=True)], sources)


def choose(curves, sources):
    positive = [c for c in curves if c["step"]]
    best = min(positive, key=lambda c: (c["bce"]["mean"], c["step"]))
    return min(
        c["step"]
        for c in positive
        if (d := paired(c["leaf_family"], best["leaf_family"], sources))["mean"]
        <= d["se"]
    )


def groups(rows):
    lookup = {r["family"]: r["source"] for r in rows}
    indexes = [
        torch.tensor([i for i, r in enumerate(rows) if r["source"] == s])
        for s in ("human", "legal")
    ]
    draws = [
        (ix, pv_fit.Families([rows[int(i)]["family"] for i in ix])) for ix in indexes
    ]
    return draws, [lookup[k] for k in sorted(lookup)]


def child(rows):
    return iteration.tensor(
        [dict(inputs=b["child"]) for r in rows for b in r["branches"]]
    ).reshape(len(rows), 2, 2, network.MAX_PIECES)


def labels(inputs):
    outputs = defaultdict(list)
    for i, x in enumerate(inputs):
        own = x[0]
        k = next(n % 64 for n in own if n // 64 == 5)
        shield = sum(
            n < 64 and n // 8 == k // 8 + 1 and abs(n % 8 - k % 8) <= 1 for n in own
        )
        balance = sum(
            (1 if n < 384 else -1) * (1, 3, 3, 5, 9, 0)[n // 64 % 6] for n in own
        )
        phase = "early" if len(own) > 24 else "middle" if len(own) > 12 else "late"
        for tag in (
            phase,
            "king-" + ("left" if k % 8 < 3 else "right" if k % 8 > 4 else "center"),
            "shield-" + str(shield),
            "material-"
            + ("ahead" if balance > 0 else "behind" if balance < 0 else "even"),
        ):
            outputs[tag].append(i)
    return outputs


def stratify(values, families, strata):
    """Unequal family sizes must not give one history several votes."""
    result = {}
    for tag, indexes in strata.items():
        observations = defaultdict(list)
        for i in indexes:
            observations[families[i]].append(values[i])
        vals = [mean(v) for v in observations.values()]
        result[tag] = dict(
            n=len(indexes),
            families=len(vals),
            mean=mean(vals),
            se=stdev(vals) / math.sqrt(len(vals)) if len(vals) > 1 else None,
        )
    return result


class Monitor:
    def __init__(self, rows, work):
        self.rows = rows
        self.x, self.sign, self.targets, self.families = pv_fit.pair_data(rows)
        self.child = child(rows)
        self.roots = iteration.tensor(rows)
        self.outcomes = torch.tensor([r["outcome"] for r in rows], dtype=torch.float64)
        self.splits = labels([b["tip"] for r in rows for b in r["branches"]])
        self.root_splits = labels([r["inputs"] for r in rows])
        self.names = [r["family"] for r in rows]
        _, self.sources = groups(rows)
        old = cv.protected_lineage(
            work / "datasets",
            cv.MONITOR,
            ("validation",),
            assets.cloud(network.GAME, network.PROFILE),
        )
        self.anchor = cv.Monitor(old, 0.25)
        if len(self.anchor.inputs) != 45618:
            raise ValueError("wrong development anchor monitor")

    @torch.no_grad()
    def measure(self, model, step):
        raw = network.export(model)

        def cp(x):
            return (
                cv.exported_scores(raw, x.flatten(0, 1))
                .reshape(len(self.rows), 2)
                .double()
            )

        predicted = cp(self.x) * self.sign
        child_pred = -cp(self.child)
        leaf = self.families.means(
            pv_fit.loss("pointwise", predicted, self.targets.double())
        )
        child_loss = self.families.means(
            pv_fit.loss("pointwise", child_pred, self.targets.double())
        )
        leaf_mse = self.families.means(
            (
                trainer._soft_labels(predicted)
                - trainer._soft_labels(self.targets.double())
            )
            .square()
            .mean(1)
        )
        root = trainer._soft_labels(cv.exported_scores(raw, self.roots).double())
        outcomes = self.families.means((root - self.outcomes).square())
        old, anchor = self.anchor.evaluate(model)
        residual = (
            (
                trainer._soft_labels(predicted)
                - trainer._soft_labels(self.targets.double())
            )
            * self.sign
        ).flatten()
        tips = [name for name in self.names for _ in range(2)]
        leaf_target = trainer._soft_labels(self.targets.double())

        def branch_bce(values):
            scores = values * trainer.LOG_ODDS_PER_CP
            return (
                torch.nn.functional.binary_cross_entropy_with_logits(
                    scores, leaf_target, reduction="none"
                )
                .flatten()
                .tolist()
            )

        bins = dict(
            tip_residual=stratify(residual.tolist(), tips, self.splits),
            tip_mse=stratify(residual.square().tolist(), tips, self.splits),
            leaf_bce=stratify(branch_bce(predicted), tips, self.splits),
            child_bce=stratify(branch_bce(child_pred), tips, self.splits),
            root_brier=stratify(
                (root - self.outcomes).square().tolist(), self.names, self.root_splits
            ),
        )
        lanes = model.lanes(self.x.flatten(0, 1))
        return dict(
            step=step,
            model=digest(raw),
            bce=describe(leaf.tolist(), self.sources),
            child_bce=describe(child_loss.tolist(), self.sources),
            leaf_mse=describe(leaf_mse.tolist(), self.sources),
            brier=describe(outcomes.tolist(), self.sources),
            leaf_family=leaf.tolist(),
            child_family=child_loss.tolist(),
            brier_family=outcomes.tolist(),
            anchor=anchor,
            anchor_family=old.tolist(),
            residuals=bins,
            activation_low=float((lanes == 0).double().mean()),
            activation_high=float((lanes == 1).double().mean()),
        )


def checked_parent(work):
    remote = lifecycle.store()
    record = lifecycle.read_generation(work, common.F1, remote)
    if record["status"] != "qualified" or record["model"]["sha256"] != common.MODEL:
        raise ValueError("wrong optimization parent")
    sel = record["settings"]
    return dict(
        model_id=common.MODEL,
        export_id=record["model"]["export_id"],
        training_id=sel["training_id"],
        checkpoint_step=sel["checkpoint_step"],
    )


def support(corpus):
    comparison = corpus["counts"]["retained"]
    return min(comparison["rows"], comparison["families"]) >= 1024


def fit(store, cfg, work, slot, *, attribution_step=None):
    names = cfg["arms"]
    if len(names) != cfg["tasks"] or len(set(names)) != len(names):
        raise ValueError("incorrect fit allocation")
    name = names[slot]
    corpus = common.fetch(store, cfg["corpus"])
    if (
        corpus["approval"] != campaign.APPROVAL
        or corpus["reservation"] != cfg["reservation"]
    ):
        raise ValueError("wrong training corpus")
    field, weight, child_only = RECIPES[name]
    if field in ("archived", "retained") and not support(corpus):
        raise ValueError("insufficient common families for the source comparison")
    if attribution_step is not None and attribution_step not in (12288, 16384):
        raise ValueError("only the two extension checkpoints can need completion")
    rows = common.fetch(store, corpus["data"][field])
    val = common.fetch(store, corpus["data"]["monitor"])
    torch.set_num_threads(2)
    torch.manual_seed(campaign.SEED)
    torch.use_deterministic_algorithms(True)
    parent = checked_parent(work)
    remote = lifecycle.store()
    spec = dict(
        config=dict(parent_generation=common.F1, defer_test=True, width=64),
        datasets=corpus["datasets"],
        corpus=cfg["corpus"],
        parent=parent,
        image=cfg["image"],
        implementation=file_hash(__file__),
        arm=name,
        learner=field,
        leaf_weight=weight,
        child_only=child_only,
        seed=campaign.SEED,
        schedule=list(STEPS),
        batch=[256, 64],
        learning_rates=[0.0003, 0.0001],
        outcome_weight_anchor=0.25,
    )
    identity = digest(encode(spec))
    ax, ay, af = iteration.anchors(store, corpus["anchors"])
    px, ps, pt, _ = pv_fit.pair_data(rows)
    if child_only:
        px = child(rows)
        ps = -torch.ones_like(ps)
    draws, _ = groups(rows)
    monitor = Monitor(val, work)
    rng = torch.Generator().manual_seed(campaign.SEED)
    model = network.Network(64)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.0003, foreach=False)
    latest = lifecycle.latest_checkpoint(work, identity, remote)
    if attribution_step is not None:
        _, fitted = registered(store, name)
        if (
            not latest
            or latest < 8192
            or fitted["run"]["training_id"] != identity
            or latest > attribution_step
        ):
            raise ValueError("control extension needs the original plateau checkpoint")
    if latest:
        _, state = lifecycle.read_checkpoint(work, identity, latest, remote)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        rng.set_state(state["sampling_rng"])
        torch.set_rng_state(state["rng"])
    else:
        _, init = lifecycle.read_checkpoint(
            work, parent["training_id"], parent["checkpoint_step"], remote
        )
        model.load_state_dict(init["model"])
        if digest(network.export(model)) != common.MODEL:
            raise ValueError("F1 weights differ from the qualified export")
        state = dict(step=0, curves=[monitor.measure(model, 0)], end=None)
    for target in STEPS:
        if attribution_step is not None and target > attribution_step:
            break
        if target <= state["step"] or (state["end"] and attribution_step is None):
            continue
        rate = 0.0003 if target <= 2048 else 0.0001
        for group in optimizer.param_groups:
            group["lr"] = rate
        norms = []
        while state["step"] < target:
            a = af.sample(256, rng)
            b = torch.cat([ix[f.sample(32, rng)] for ix, f in draws])
            scalar = trainer._loss(model, ax[a], ay[a]).mean()
            cp = model(px[b].flatten(0, 1)).reshape(-1, 2) * ps[b]
            point = pv_fit.loss("pointwise", cp, pt[b]).mean()
            if state["step"] % 256 == 0:

                def norm(loss):
                    grad = torch.autograd.grad(
                        loss, tuple(model.parameters()), retain_graph=True
                    )
                    return math.sqrt(sum(float(g.square().sum()) for g in grad))

                norms.append(
                    [
                        float(scalar.detach()),
                        float(point.detach()),
                        norm(scalar),
                        norm(weight * point),
                    ]
                )
            optimizer.zero_grad(set_to_none=True)
            (scalar + weight * point).backward()
            optimizer.step()
            model.constrain()
            state["step"] += 1
        metrics = monitor.measure(model, target)
        metrics["batch_mean"] = [mean(v) for v in zip(*norms)]
        metrics["rate"] = rate
        prev = state["curves"][-1]
        delta = paired(prev["leaf_family"], metrics["leaf_family"], monitor.sources)
        metrics["improvement"] = delta
        state["curves"].append(metrics)
        if target >= 8192 and (target == 16384 or delta["mean"] <= delta["se"]):
            state["end"] = "limit" if target == 16384 else "plateau"
        state.update(
            model=model.state_dict(),
            optimizer=optimizer.state_dict(),
            sampling_rng=rng.get_state(),
            rng=torch.get_rng_state(),
        )
        lifecycle.save_checkpoint(work, spec, state, remote)
    if attribution_step is not None:
        # This export cannot change the already registered panel or fit.
        return width.export_checkpoint(work, remote, spec, attribution_step, 64)
    step = choose(state["curves"], monitor.sources)
    selected = width.export_checkpoint(work, remote, spec, step, 64)
    matched = width.export_checkpoint(work, remote, spec, 2048, 64)
    return common.save(
        store,
        "study/fits/" + name + ".json.gz",
        dict(
            name=name,
            run=selected,
            matched=matched,
            parent=parent,
            recipe=RECIPES[name],
            corpus=cfg["corpus"],
            monitor=corpus["data"]["monitor"],
            sources=monitor.sources,
            curves=state["curves"],
            end=state["end"],
            step=state["step"],
        ),
    )


def registered(store, name):
    key = f"study/fits/{name}.json.gz"
    raw = store.get(key)
    ref = dict(key=key, sha256=digest(raw))
    return ref, common.fetch(store, ref)


def lock(store, cfg, work, slot):
    if slot or cfg["tasks"] != 1:
        raise ValueError("one pre-panel registration required")
    corpus = common.fetch(store, cfg["corpus"])
    if corpus["reservation"] != cfg["reservation"]:
        raise ValueError("panel reservation changed")
    parent = checked_parent(work)
    arms = {"qualified-f1": dict(run={k: parent[k] for k in ("model_id", "export_id")})}
    bulk = "midpoint" if corpus["size"] == 4096 else "broad-leaf"
    priority = [bulk, "broad-legacy", "broad-light"]
    source = cfg["small"]
    matched = common.fetch(store, source)
    if support(matched):
        priority.extend(("retained-leaf", "retained-legacy"))
    for name in priority:
        ref, row = registered(store, name)
        current = source if name.startswith("retained") else cfg["corpus"]
        if (
            row["corpus"] != current
            or row["parent"] != parent
            or row["recipe"] != list(RECIPES[name])
            or row["monitor"]["sha256"] != corpus["data"]["monitor"]["sha256"]
            or row["run"]["checkpoint_step"] != choose(row["curves"], row["sources"])
        ):
            raise ValueError("wrong model, monitor, objective or checkpoint")
        run = row["run"]
        spec, state = lifecycle.read_checkpoint(
            work, run["training_id"], run["checkpoint_step"], lifecycle.store()
        )
        net = network.Network(64)
        net.load_state_dict(state["model"])
        if spec["arm"] != name or digest(network.export(net)) != run["model_id"]:
            raise ValueError("locked bytes differ from serialized checkpoint")
        arms[name] = dict(run=run, source=ref, recipe=row["recipe"])
    if matched["data"]["monitor"]["sha256"] != corpus["data"]["monitor"]["sha256"]:
        raise ValueError("fresh monitoring set changed across the expansion")
    return common.save(
        store,
        "study/panel-lock.json",
        dict(
            priority=priority,
            arms=arms,
            corpus=cfg["corpus"],
            small=cfg["small"],
            reservation=cfg["reservation"],
        ),
    )


def entrants(store, cfg):
    previous = common.fetch(store, cfg["lock"])
    if (
        cfg["lock"]["key"] != "study/panel-lock.json"
        or previous["corpus"] != cfg["corpus"]
        or previous["reservation"] != cfg["reservation"]
    ):
        raise ValueError("move panel is not the pre-registered selection")
    return previous


def panel(store, cfg, work, slot):
    return moves.collect(store, cfg, work, slot, locked=entrants(store, cfg)["arms"])


def select(store, cfg, work, slot):
    if slot or cfg["tasks"] != 1:
        raise ValueError("one ordered selection")
    record = entrants(store, cfg)
    arms = record["arms"]
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["panel"])
    rows = [openings.get(store, f"study/panel/{i:03}.json.gz") for i in range(256)]
    expected = digest(
        encode(
            [
                cfg["corpus"],
                res["banks"]["panel"],
                arms,
                1000,
                24,
                old_supply.DEEP,
                cfg["panel_image"],
            ]
        )
    )
    for r, o in zip(rows, roots, strict=True):
        if (r["opening"], r["family"], r["signature"], set(r["moves"])) != (
            o["id"],
            o["family"],
            expected,
            set(arms),
        ):
            raise ValueError("panel does not match fixed starts/models")
    f1 = diagnostics.install_baseline(store, work)

    def delta(a, b, key):
        return moves.stratified(
            [
                (
                    r["opening"].split("-")[0],
                    r["judgments"][r["moves"][a]["move"]][key]
                    - r["judgments"][r["moves"][b]["move"]][key],
                )
                for r in rows
            ]
        )

    evidence = {}
    for name, arm in arms.items():
        diagnostics.register(store, name, arm["run"])
        player = matches.stage_players(store, work, name)[0]
        try:
            checked = performance.integer_parity(work, player, roots[:32])
        except ValueError as error:
            if name == f1:
                raise
            checked = dict(failed=str(error))
        evidence[name] = dict(
            parity=checked,
            changed=sum(
                r["moves"][name]["move"] != r["moves"][f1]["move"] for r in rows
            ),
            learned=delta(name, f1, "f1"),
            classical=delta(name, f1, "classical"),
        )
    eligible = [
        name
        for name in record["priority"]
        if evidence[name]["changed"] >= 8 and "failed" not in evidence[name]["parity"]
    ]
    result = dict(
        status="unchanged",
        lock=cfg["lock"],
        metrics=evidence,
        panel_signature=expected,
        contenders=arms,
        reference=f1,
        source=cfg["corpus"],
    )
    if eligible:
        best = max(eligible, key=lambda n: evidence[n]["learned"]["mean"])
        near = [n for n in eligible if (d := delta(best, n, "f1"))["mean"] <= d["se"]]
        chosen = near[0]
        run = arms[chosen]["run"]
        contrast = {
            "retained-legacy": "archive-legacy",
            "retained-leaf": "retained-child",
            "broad-legacy": record["priority"][0],
        }.get(chosen, "broad-legacy")
        control_ref, control = registered(store, contrast)
        if control["corpus"] != common.fetch(store, arms[chosen]["source"])["corpus"]:
            raise ValueError("attribution comparison belongs to a different cohort")
        remote = lifecycle.store()
        step = run["checkpoint_step"]
        spec, _ = lifecycle.read_checkpoint(
            work, control["run"]["training_id"], 2048, remote
        )
        control_run = (
            width.export_checkpoint(work, remote, spec, step, 64)
            if control["step"] >= step
            else fit(
                store,
                dict(
                    cfg,
                    tasks=1,
                    arms=[contrast],
                    corpus=control["corpus"],
                    image=spec["image"],
                ),
                work,
                0,
                attribution_step=step,
            )
        )
        result.update(
            status="locked",
            name=chosen,
            best=best,
            within_se=near,
            finalist=run,
            control=control_run,
            control_name="matched-" + contrast,
            control_source=control_ref,
        )
        provenance, _ = lifecycle.read_model_export(
            work, run["model_id"], run["export_id"], remote
        )
        baseline = lifecycle.read_generation(work, common.F1, remote)
        candidate = dict(
            status="candidate",
            engine_revision=baseline["engine_revision"],
            parent_generation=common.F1,
            candidate_generation=None,
            model=dict(sha256=run["model_id"], export_id=run["export_id"]),
            datasets=provenance["training"]["datasets"],
            match=None,
            settings=dict(
                source=campaign.STORE,
                corpus=provenance["training"]["corpus"],
                panel=expected,
                selection=chosen,
                training_id=run["training_id"],
                checkpoint_step=step,
                optimization_parent=provenance["training"]["parent"],
                study_image=cfg["panel_image"],
            ),
        )
        result["generation"] = lifecycle.save_generation(work, candidate, None, remote)
        if lifecycle.read_generation(work, result["generation"], remote) != candidate:
            raise ValueError("candidate generation readback changed")
    return common.save(store, "study/selection.json", result)


def diagnose(store, cfg, work, slot):
    lock = common.fetch(store, cfg["selection"])
    if lock["status"] != "locked" or slot or cfg["tasks"] != 1:
        raise ValueError("diagnostics require one locked challenger")
    f1 = diagnostics.install_baseline(store, work)
    name = diagnostics.register(store, "learned-finalist", lock["finalist"])
    players = matches.stage_players(store, work, name, f1)
    res = common.fetch(store, cfg["reservation"])
    roots = common.fetch(store, res["banks"]["panel"])[:32]
    fixed = performance.fixed_samples(
        players, roots, matches.physical_cpus(), 2, 0, work
    )
    result = {}
    for i, (tag, player) in enumerate(zip((name, f1), players, strict=True)):
        tests = performance.diagnostics(
            GCSStore(campaign.EVIDENCE), work, tag, [player]
        )
        if tests["positions"] != 146 or len(tests["tactics"]) != 4:
            raise ValueError("incomplete blunder or tactical diagnostic")
        result[tag] = dict(
            model=player["model_identity"],
            parity=performance.integer_parity(work, player, roots),
            fixed=fixed[i],
            median_nps=median(r["nps"] for r in fixed[i]),
            median_depth=median(r["depth"] for r in fixed[i]),
            **tests,
        )
    return common.save(
        store, "study/diagnostics.json", dict(selection=cfg["selection"], checks=result)
    )
