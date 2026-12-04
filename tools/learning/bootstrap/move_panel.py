"""One preassigned saved history per family for independent fixed-work move comparisons."""

from concurrent.futures import ThreadPoolExecutor
import gzip
import statistics
import subprocess

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, network
from tools.strength import workflow
from . import audit, catalog, convergence as c, matches, performance


def panel_histories(store, rows, families, previous):
    selected = set(
        sorted(families, key=lambda f: digest(encode(["cv-judgment-1", f])))[:256]
    )
    wanted = {}
    for row in rows:
        if row["family"] in selected:
            wanted.setdefault(row["game_id"], []).append((row["family"], row["ply"]))
    starts = {r["id"]: r for r in previous["starts"]}
    remote = assets.cloud(network.GAME, network.PROFILE)
    manifest = assets.checked_manifest(
        remote.get(c.DATASET + "/manifest.json"), c.DATASET
    )
    best = {}
    found = set()
    for shard in manifest["shards"]["games"]:
        raw = remote.get(c.DATASET + "/" + shard["name"])
        if len(raw) != shard["bytes"] or digest(raw) != shard["sha256"]:
            raise ValueError("original game shard checksum differs")
        for line in gzip.decompress(raw).splitlines():
            game = decode(line)
            name = game["opening_id"]
            if name not in wanted:
                continue
            if name in found:
                raise ValueError("duplicate original game")
            found.add(name)
            for family, ply in wanted[name]:
                if ply >= len(game["moves"]) or starts[name]["family"] != family:
                    raise ValueError("selected history missing from its native family")
                history = starts[name]["moves"] + game["moves"][:ply]
                rank = digest(encode(["cv-judge-position", family, history]))
                if family not in best or rank < best[family][0]:
                    best[family] = (
                        rank,
                        dict(id=name + "-" + str(ply), family=family, moves=history),
                    )
    if found != set(wanted) or set(best) != selected:
        raise ValueError("comparison histories are incomplete")
    panel = [r for _, r in sorted(best.values())]
    assets.put(store, f"{c.PREFIX}/move-panel.json", encode(panel))
    return panel


def value_after(root, move):
    history = root["moves"] + [move]
    after = workflow.position(catalog.TOOLS, dict(moves=history))
    white = after["score_first_twice"]
    if white is not None:
        score = white / 2 if len(root["moves"]) % 2 == 0 else 1 - white / 2
        return dict(kind="native-terminal", value=score, root=after["root"])
    query = dict(moves=history, searches={"judge": [16, 524288]})
    proc = subprocess.run(
        ["/opt/engines/chess_teacher"],
        input=encode(query),
        capture_output=True,
        check=True,
    )
    reply = decode(proc.stdout)["searches"]["judge"]
    if reply["kind"] == "claim":
        return dict(kind="claim", value=0.5, search=reply)
    if reply["kind"] != "move" or reply["score"] is None or reply["depth"] < 1:
        raise ValueError("classical judge returned an unexplained non-comparable reply")
    if reply["mate"]:
        return dict(kind="mate", value=int(reply["score"] < 0), search=reply)
    return dict(kind="finite", value=audit.probability(-reply["score"]), search=reply)


def judge(panel, players, work, evidence):
    cpus = matches.physical_cpus()
    series = digest(encode([panel, sorted(players), 50000, 524288, 16]))

    def lane(slot):
        values = []
        cpu = cpus[slot]
        for root in panel[slot :: len(cpus)]:
            key = f"selection/move-parts/{series}/{root['family']}.json"
            if evidence.exists(key):
                saved = decode(evidence.get(key))
                if saved["family"] != root["family"] or saved["id"] != root["id"]:
                    raise ValueError("cached move judgment has wrong identity")
                values.append(saved)
                continue
            prepared = workflow.position(catalog.TOOLS, dict(moves=root["moves"]))
            if prepared["score_first_twice"] is not None:
                item = dict(
                    family=root["family"],
                    id=root["id"],
                    excluded="terminal before search",
                    terminal=prepared["score_first_twice"],
                )
                assets.put(evidence, key, encode(item))
                values.append(item)
                continue
            moves = {}
            for name, player in players.items():
                auto = dict(
                    player,
                    options=player["options"]
                    + [dict(name="ClaimPolicy", value="auto")],
                )
                moves[name] = performance.bench(auto, root, cpu, work)
            choices = {v["move"] for v in moves.values()}
            if "0000" in choices:
                raise ValueError("null UCI move at an adjudicated nonterminal root")
            result = (
                {m: value_after(root, m) for m in sorted(choices)}
                if len(choices) > 1
                else {next(iter(choices)): dict(kind="agreement", value=0.5)}
            )
            item = dict(
                family=root["family"], id=root["id"], moves=moves, judgments=result
            )
            if not evidence.put(key, encode(item)):
                item = decode(evidence.get(key))
            values.append(item)
        return values

    with ThreadPoolExecutor(len(cpus)) as pool:
        rows = [r for group in pool.map(lane, range(len(cpus))) for r in group]
    rows.sort(key=lambda r: r["family"])
    assets.put(
        evidence,
        "selection/moves.jsonl.gz",
        gzip.compress(b"".join(encode(r) for r in rows), mtime=0),
    )
    return rows


def contrasts(values, other):
    if values.keys() != other.keys():
        raise ValueError("paired comparison requires identical family keys")
    return audit.cluster((k, v - other[k]) for k, v in values.items())


def shortlist(exports, rows):
    masked = [r for r in rows if "excluded" not in r]
    if len(masked) < 2:
        raise ValueError("insufficient comparable move histories")
    scores = {
        i: {r["family"]: r["judgments"][r["moves"][i]["move"]]["value"] for r in masked}
        for i in exports
    }
    admitted = []
    metrics = {}
    for i, item in exports.items():
        fit = contrasts(exports[c.MODEL]["family_mse"], item["family_mse"])
        play = contrasts(scores[i], scores[c.MODEL])
        accept = i != c.MODEL and (
            (fit["mean"] > fit["se"] and play["mean"] >= -play["se"])
            or play["mean"] > play["se"]
        )
        metrics[i] = dict(
            blended_gain=fit,
            move_gain=play,
            admitted=accept,
            nps=statistics.median(r["moves"][i]["nps"] for r in masked),
        )
        if accept:
            admitted.append(i)
    if not admitted:
        return [], metrics
    first = min(admitted, key=lambda i: (exports[i]["metrics"]["mse"], i))
    challenger = max(admitted, key=lambda i: (metrics[i]["move_gain"]["mean"], i))
    chosen = [first]
    if challenger != first:
        diff = contrasts(scores[challenger], scores[first])
        count = sum(
            r["moves"][challenger]["move"] != r["moves"][first]["move"] for r in masked
        )
        metrics[challenger].update(vs_leader=diff, changed_moves=count)
        if diff["mean"] > diff["se"] and count >= 10:
            chosen.append(challenger)
    return chosen, metrics
