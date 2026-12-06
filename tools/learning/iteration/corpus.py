"""Admit same-role histories, match per-family counts, and freeze the common classical anchor."""

from collections import Counter, defaultdict
import gzip
import subprocess
from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate, network
from tools.learning.bootstrap import catalog, matches, pv_data as pv, pv_labels
from . import common, supply


def successors(banks, engine=matches.ENGINE):
    # The regular rules shell enumerates all legal successors, before any candidate chooses.
    roots = list(banks)
    out = set()
    for part in generate.batches(roots, 128):
        command = []
        for r in part:
            command.extend(
                ["position startpos", "move " + " ".join(r["moves"]), "legal"]
            )
        result = subprocess.run(
            [engine, "--game", "chess", "shell"],
            input="\n".join(command + ["quit"]) + "\n",
            capture_output=True,
            text=True,
            check=True,
        )
        replies = [
            line.split()
            for line in result.stdout.splitlines()
            if line.startswith("legal ")
        ]
        for op, (_, count, *moves) in zip(part, replies, strict=True):
            if len(moves) != int(count) or not moves:
                raise ValueError("invalid admitted opening")
            out.update(catalog.identities({"moves": op["moves"] + [m]} for m in moves))
    return out


def materialize_successors(store, cfg, work):
    res = common.fetch(store, cfg["reservation"])
    keys = set()
    for ref in res["banks"].values():
        keys.update(successors(common.fetch(store, ref)))
    return common.save(
        store,
        "supply/reserved-successors.json.gz",
        dict(reservation=cfg["reservation"], keys=sorted(keys)),
    )


def role_match(role, historical, known_old, self_play):
    if role == "train":
        return historical == 0 or historical == pv.TRAIN
    # The older labels combine original validation and nontraining exposures in PROTECTED.
    # A self-play hash may rejoin it only when this specific archived validation row proves its role.
    return historical == 0 or (
        historical == pv.PROTECTED and (not self_play or known_old)
    )


def publish_self_play(
    remote, work, study, cohort, games, reserved, provenance, *, source=common.STORE
):
    # Existing archived positions keep their original dataset/game/ply identities.
    # This independent standard learning asset stores the admitted new population only.
    stage = work / "self-play-dataset"
    stage.mkdir()
    writers = {k: assets.Shards(stage, k) for k in assets.KINDS}
    import mshogi_learning as native

    # A forced-action overlay has no observed outcome for its counterfactual
    # moves. Publish its real games, never invent ordinary scalar sample rows.
    overlay = provenance.get("projection") == "forced-child-pointwise"
    if overlay and (study or any(o["role"] != "fresh" for o in cohort)):
        raise ValueError("a trajectory overlay may only store fresh training games")
    stable = {op["id"]: op["family"] for op in cohort}
    for group in generate.batches(reserved, 256):
        roots = native.encode_roots([{"moves": op["moves"]} for op in group])
        for op, inputs in zip(group, roots, strict=True):
            writers["reserved"].add(dict(opening=op, input=inputs))
    for group in generate.batches(cohort, 256):
        roots = native.encode_roots([{"moves": op["moves"]} for op in group])
        for op, inputs in zip(group, roots, strict=True):
            # Keep the original stable role ID on every standard row. Store the transposition
            # cluster in the game and dataset provenance for all family-level measurements.
            if not overlay and generate.partition(op["family"]) != op["role"]:
                raise ValueError("stable split changed")
            writers["openings"].add(
                dict(id=op["id"], family=op["family"], moves=op["moves"])
            )
            writers["games"].add(
                dict(
                    games[op["id"]],
                    opening_id=op["id"],
                    family=op["family"],
                    cluster=op["cluster"],
                    root_input_sha256=generate.input_key(inputs).hex(),
                )
            )
    for row in study:
        new = row["self_play"]
        if "inherited" in new:
            continue
        writers[row["role"]].add(
            dict(
                inputs=new["inputs"],
                teacher_cp=new["scores"]["selected"],
                result_to_move=new["outcome"],
                family=stable[row["id"]],
                cluster=row["cluster"],
                game_id=row["id"],
                ply=new["ply"],
                paired_archive_dataset=provenance["archive"],
                paired_archive_game=row["id"],
                paired_archive_ply=row["old"]["ply"],
            )
        )
    manifest = dict(
        schema=assets.SCHEMA,
        game=network.GAME,
        profile=network.PROFILE,
        encoding=network.ENCODING,
        parents=[provenance["archive"]],
        parent_generation=common.F1,
        source=source,
        provenance=provenance,
        shards={k: v.flush() for k, v in writers.items()},
    )
    raw = encode(manifest)
    identity = digest(raw)
    assets.checked_manifest(raw, identity)
    for shards in manifest["shards"].values():
        for shard in shards:
            assets.put(
                remote,
                identity + "/" + shard["name"],
                (stage / shard["name"]).read_bytes(),
            )
    assets.put(remote, identity + "/manifest.json", raw)
    if remote.get(identity + "/manifest.json") != raw:
        raise ValueError("dataset manifest readback failed")
    return identity


def assemble(store, cfg, work):
    original = common.fetch(store, cfg["original"])
    res = common.fetch(store, cfg["reservation"])
    dirs = common.fetch(store, cfg["anchors"])
    choice = common.fetch(store, cfg["choice"])
    if (
        choice["prefix"]
        or choice["original"] != cfg["original"]
        or original["reservation"] != cfg["reservation"]
    ):
        raise ValueError("wrong teacher or reservation")
    old_store = common.original()
    historical = decode(old_store.get(pv.PREFIX + "/reservation.json"))
    roles = pv_labels.inputs(old_store, historical["aliases"])
    blocked = set(common.fetch(store, res["protected"]))
    children = common.fetch(store, cfg["children"])
    if children["reservation"] != cfg["reservation"]:
        raise ValueError("wrong successor reservation")
    blocked.update(children["keys"])
    sealed = set()
    test = common.fetch(store, res["banks"]["test"])
    sealed_rows = []
    for i in range(0, 256, supply.SHARD):
        aliases = decode(
            gzip.decompress(store.get(supply.candidate_key("sealed-aliases", i)))
        )
        if [r["family"] for r in aliases] != [
            r["family"] for r in test[i : i + supply.SHARD]
        ]:
            raise ValueError("sealed projection has the wrong families")
        sealed_rows.extend(aliases)
    owners = defaultdict(set)
    for row in sealed_rows:
        for s in row["samples"]:
            owners[s["key"]].add(row["family"])
    # Sealed examples must also be novel with respect to the qualified model's ancestry.
    # A test game may contain its own reserved root or child. Exclude these conservatively.
    keep = []
    sealed_skip = Counter()
    for row in sealed_rows:
        saved = []
        for s in row["samples"]:
            k = s["key"]
            if k in sealed or len(owners[k]) != 1:
                sealed_skip["duplicate_or_cross_family"] += 1
            elif k in blocked or bytes.fromhex(k) in roles:
                sealed_skip["historical_or_reserved"] += 1
            else:
                saved.append(s)
            sealed.add(k)
        keep.append(dict(family=row["family"], id=row["id"], samples=saved))
    sealed_ref = common.save(
        store, "study/sealed-admitted.json.gz", dict(families=keep, counts=sealed_skip)
    )
    blocked.update(sealed)
    cohort = common.fetch(store, res["cohort"])
    # Scan both populations before admitting either. Duplicate vectors keep one role/family.
    identities = defaultdict(set)
    by_family = {}
    true_games = {}
    receipts = []
    for i in range(0, 2048, supply.SHARD):
        pair = {}
        for pop in ("old", "self"):
            receipt = decode(
                gzip.decompress(store.get(supply.candidate_key(pop + "-work", i)))
            )["ref"]
            receipts.append(receipt)
            loaded = common.fetch(store, receipt)
            source = loaded["source"]
            if (
                source["source"],
                source["reservation"],
                source["model"],
                source["index"],
                source["mode"],
            ) != (cfg["original"], cfg["reservation"], common.MODEL, i, pop):
                raise ValueError("supplier provenance mismatch")
            if pop == "self" and source["tier"] != choice["tier"]:
                raise ValueError("incorrect self-play teacher")
            pair[pop] = loaded["games"]
            if [r["opening"] for r in pair[pop]] != cohort[i : i + supply.SHARD] or [
                r["index"] for r in pair[pop]
            ] != list(range(i, i + supply.SHARD)):
                raise ValueError("wrong identity/order in a matched shard")
        for a, b in zip(pair["old"], pair["self"], strict=True):
            op = a["opening"]
            if op != b["opening"] or op["cluster"] in by_family:
                raise ValueError("mismatched study family")
            by_family[op["cluster"]] = (op, a["samples"], b["samples"])
            true_games[op["id"]] = supply.joined_game(b, choice["tier"])
            for sample in a["samples"] + b["samples"]:
                key = generate.input_key(sample["inputs"]).hex()
                if key != sample["key"]:
                    raise ValueError("invalid sample alias")
                identities[key].add((op["role"], op["cluster"]))
    counts = Counter()
    study = []
    for fam, (op, old, fresh) in by_family.items():
        known = {s["key"] for s in old}
        pools = []
        for is_self, rows in ((False, old), (True, fresh)):
            samples = []
            seen = set()
            for s in rows:
                k = s["key"]
                reason = None
                labels = ("selected",) if is_self else ("deep", "shallow")
                if k in blocked:
                    reason = "protected"
                elif len(identities[k]) > 1:
                    reason = "cross_family"
                elif k in seen:
                    reason = "within_game_duplicate"
                elif not role_match(
                    op["role"], roles.get(bytes.fromhex(k), 0), k in known, is_self
                ):
                    reason = "historical_other_role"
                elif not all(supply.finite(s["labels"][name]) for name in labels):
                    reason = "unusable_teacher"
                if reason:
                    counts[f"{op['role']}-{'self' if is_self else 'old'}-{reason}"] += 1
                else:
                    seen.add(k)
                    samples.append(
                        dict(
                            inputs=s["inputs"],
                            key=k,
                            ply=s["ply"],
                            outcome=s["result_to_move"],
                            phase="early"
                            if len(s["inputs"][0]) > 24
                            else "middle"
                            if len(s["inputs"][0]) > 12
                            else "late",
                            scores={name: s["labels"][name]["score"] for name in labels}
                            | ({} if is_self else {"classical": s["teacher_cp"]}),
                        )
                    )
            pools.append(
                sorted(samples, key=lambda r: common.rank("matched", fam, r["ply"]))
            )
        n = min(map(len, pools))
        if n == 0:
            counts[op["role"] + "-empty_family"] += 1
        for first, second in zip(pools[0][:n], pools[1][:n], strict=True):
            study.append(
                dict(
                    cluster=fam,
                    role=op["role"],
                    source=op["source"],
                    id=op["id"],
                    old=first,
                    self_play=second,
                )
            )
    # Agreement on an inherited same-role position is genuine study evidence. Annotate
    # its exact retained parent observation; canonical child shards only need novel inputs.
    remote = assets.cloud(network.GAME, network.PROFILE)
    source = pv.lineage(remote)
    repeated = {
        row["self_play"]["key"]
        for row in study
        if bytes.fromhex(row["self_play"]["key"]) in roles
    }
    links = {}
    for identity, manifest in source.items():
        for role in ("train", "validation"):
            for prior in pv.verified_rows(remote, manifest, identity, role):
                key = generate.input_key(prior["inputs"]).hex()
                if key in repeated:
                    if key in links:
                        raise ValueError("duplicate inherited observation")
                    links[key] = dict(
                        dataset=identity,
                        game=prior["game_id"],
                        ply=prior["ply"],
                        role=role,
                    )
    for row in study:
        new = row["self_play"]
        if new["key"] in links:
            prior = links[new["key"]]
            if prior["role"] != row["role"]:
                raise ValueError("wrong inherited role")
            new["inherited"] = prior
            counts["inherited_" + row["role"]] += 1
    refs = {}
    for role in ("train", "validation"):
        rows = [r for r in study if r["role"] == role]
        refs[role] = common.save(store, "study/" + role + ".json.gz", rows)
    # Avoid counting any study history in the shared half of the training mix.
    seen = set(identities) | blocked
    remote = assets.cloud(network.GAME, network.PROFILE)
    anchor = []
    anchor_refs = []

    def flush():
        anchor_refs.append(
            common.save(
                store, f"study/anchor/{len(anchor_refs):04}.json.gz", list(anchor)
            )
        )
        anchor.clear()

    for identity, manifest in source.items():
        for r in pv.verified_rows(remote, manifest, identity, "train"):
            if r["family"] not in dirs:
                continue
            k = generate.input_key(r["inputs"])
            if k.hex() in seen or roles[k] != pv.TRAIN:
                continue
            seen.add(k.hex())
            anchor.append(
                dict(
                    inputs=r["inputs"],
                    cp=r["teacher_cp"],
                    outcome=r["result_to_move"],
                    cluster=dirs[r["family"]],
                )
            )
            counts["anchors"] += 1
            if len(anchor) == 16384:
                flush()
    if anchor:
        flush()
    provenance = dict(
        archive=original["dataset"],
        attached_teacher=supply.attached_teacher(choice["tier"]),
        deferred_play_fields="Original game settings describe movement; per-shard tier (depth 24) describes later attached labels, for both study and sealed games.",
        reservation=cfg["reservation"],
        choice=cfg["choice"],
        overlays=refs,
        anchor=anchor_refs,
        games=receipts,
        sealed=sealed_ref,
        test_targets=[
            decode(gzip.decompress(store.get(supply.candidate_key("sealed-work", i))))[
                "ref"
            ]
            for i in range(0, 256, supply.SHARD)
        ],
    )
    reserved = [op for ref in res["banks"].values() for op in common.fetch(store, ref)]
    binding = common.save(
        store,
        "supply/attached-teacher.json",
        dict(
            teacher=provenance["attached_teacher"],
            choice=cfg["choice"],
            source=cfg["original"],
            study=[r for r in receipts if "/self/" in r["key"]],
            sealed=provenance["test_targets"],
            deferred_play_fields=provenance["deferred_play_fields"],
        ),
    )
    provenance["teacher_binding"] = binding
    canonical = publish_self_play(
        remote, work, study, cohort, true_games, reserved, provenance
    )
    return common.save(
        store,
        "study/corpus.json",
        dict(
            data=refs,
            dataset=canonical,
            anchors=anchor_refs,
            counts=counts,
            choice=cfg["choice"],
            source=cfg["original"],
            suppliers=receipts,
            reservation=cfg["reservation"],
            sealed_aliases=len(sealed),
            sealed_projection=sealed_ref,
            assigned={
                role: dict(
                    rows=len(v := [r for r in study if r["role"] == role]),
                    families=len({r["cluster"] for r in v}),
                )
                for role in ("train", "validation")
            },
        ),
    )
