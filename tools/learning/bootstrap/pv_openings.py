"""Deferred second development bank in preassigned archive and legal-seed order."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import io
from pathlib import Path
import subprocess

from tools.experiments.core import decode, digest, encode, file_hash
from tools.learning import generate
from . import catalog, fresh_openings, generation, pv_data as d


def next_month(key):
    year, month = map(int, key.split("-"))
    return f"{year + month // 12:04}-{month % 12 + 1:02}"


def coordinates(archive, expected, month, limit):
    import chess.pgn

    if file_hash(archive) != expected:
        raise ValueError("monthly CC0 archive differs from the published checksum")
    games = []
    with subprocess.Popen(
        ["zstd", "-dc", archive], stdout=subprocess.PIPE, text=True
    ) as proc:
        for i, line in enumerate(line for line in proc.stdout if line.startswith("1.")):
            key = digest(f"msh555-pvrank-dev-v1/{month}/{i}".encode())
            games.append((key, i, line))
        if proc.wait() != 0:
            raise ValueError("truncated PGN")
    rows = []
    for key, i, text in sorted(games)[:limit]:
        game = chess.pgn.read_game(io.StringIO(text))
        if game and not game.errors:
            import itertools

            moves = [m.uci() for m in itertools.islice(game.mainline_moves(), 16)]
            if len(moves) == 16:
                rows.append(dict(id=f"human-{month}-{i}", moves=moves, rank=key))
    return dict(
        month=month,
        sha256=expected,
        parsed=min(limit, len(games)),
        games=len(games),
        rows=rows,
    )


def reserve(store, cfg):
    selection = decode(
        d.fetch(store, dict(key=d.PREFIX + "/selection.json", sha256=cfg["selection"]))
    )
    if not selection["selected"]:
        raise ValueError("no locked independently screened contender")
    corpus = decode(
        d.fetch(store, dict(key=d.PREFIX + "/corpus.json", sha256=cfg["corpus"]))
    )
    res = decode(
        d.fetch(
            store,
            dict(key=d.PREFIX + "/reservation.json", sha256=corpus["reservation"]),
        )
    )
    if selection["diagnostic"] != res["panel"]:
        raise ValueError("catalog lineage differs from locked diagnostic")
    original = generation.load_catalog(
        store,
        dict(openings_key="openings-extension.json.gz", openings_sha256=d.ORIGINAL),
    )
    a = generation.load_catalog(
        store,
        dict(
            openings_key="convergence-v1/fresh-openings-v2.json.gz",
            openings_sha256=d.BANK_A,
        ),
    )
    old = [
        dict(r)
        for k in ("starts", "qualification", "development", "performance", "exposed")
        for r in original[k]
    ]
    old += (
        a["development"]
        + catalog.tactical_roots()
        + decode(store.get("convergence-v1/move-panel.json"))
    )
    old += decode(gzip.decompress(d.fetch(store, res["panel"])))
    for r in old:
        if r.get("family", "").startswith("tactic-"):
            r.pop("family")
    catalog.annotate(old)
    aliases = gzip.decompress(d.fetch(store, res["aliases"]))
    if len(aliases) % 33:
        raise ValueError("incomplete original alias table")
    forbidden = {aliases[i : i + 32].hex() for i in range(0, len(aliases), 33)}
    aliases = gzip.decompress(d.fetch(store, corpus["new_aliases"]))
    if len(aliases) % 32:
        raise ValueError("incomplete PV alias table")
    forbidden.update(aliases[i : i + 32].hex() for i in range(0, len(aliases), 32))
    forbidden.update(d.prior_successors(store))
    panel_by_family = {
        r["family"]: r for r in decode(gzip.decompress(d.fetch(store, res["panel"])))
    }
    judged = decode(gzip.decompress(d.fetch(store, selection["judgments"])))
    if len(judged) != 512 or {r["family"] for r in judged} != set(panel_by_family):
        raise ValueError("could not protect every new move judgment")
    children = (
        dict(moves=panel_by_family[r["family"]]["moves"] + [action])
        for r in judged
        for action in r.get("judgments", {})
    )
    forbidden.update(catalog.identities(children))
    short = {r["root"] for r in old if 0 < len(r.get("moves", [])) < 8}
    candidates = []
    last = None
    for ref in cfg["monthly_archives"]:
        archive = decode(gzip.decompress(d.fetch(store, ref)))
        month = archive["month"]
        if (last is None and month != "2013-01") or (
            last
            and (last["parsed"] != last["games"] or month != next_month(last["month"]))
        ):
            raise ValueError("archive order or exhaustion differs")
        last = archive
        ordered = sorted(archive["rows"], key=lambda r: r["rank"])
        for r in ordered:
            i = int(r["id"].split("-")[-1])
            if r["rank"] != digest(f"msh555-pvrank-dev-v1/{month}/{i}".encode()):
                raise ValueError("incorrect human archive order")
        candidates.extend(ordered)
    with ThreadPoolExecutor(4) as pool:
        for i, moves in enumerate(
            pool.map(
                catalog.random_start,
                [(733723000 + i, 16) for i in range(cfg["legal_candidates"])],
            )
        ):
            if moves:
                candidates.append(dict(id=f"legal-pvrank-{733723000+i}", moves=moves))
    catalog.annotate(candidates)
    banned = fresh_openings.families(old, candidates)
    collected = {"human": [], "legal": []}
    all_counts = {"human": 198, "legal": 218}
    for batch in generate.batches(candidates, 128):
        histories = (dict(moves=r["moves"][:n]) for r in batch for n in range(1, 8))
        aliases = iter(catalog.identities(histories))
        for r in batch:
            source = r["id"].split("-")[0]
            prefix_hits = short.intersection(next(aliases) for _ in range(7))
            if (
                len(collected[source]) == all_counts[source]
                or r["family"] in banned
                or r["root"] in forbidden
                or r["prefix"] in forbidden
                or prefix_hits
            ):
                continue
            score = catalog.screen(r)
            if score is not None:
                collected[source].append(catalog.clean(r | dict(screen_score=score)))
                banned.add(r["family"])
        if all(len(collected[s]) == n for s, n in all_counts.items()):
            break
    if any(len(collected[s]) != n for s, n in all_counts.items()):
        raise ValueError(
            f"extend the ordered unseen candidate prefix: {[(s,len(v)) for s,v in collected.items()]}"
        )
    data = []
    for i in range(2):
        part = (
            collected["human"][i * 91 : (i + 1) * 91]
            + collected["legal"][i * 101 : (i + 1) * 101]
        )
        data.extend(sorted(part, key=lambda r: d.rank("clock-order", r["id"])))
    data += collected["human"][182:] + collected["legal"][202:]
    result = dict(
        development=data,
        monthly_archives=cfg["monthly_archives"],
        selection=cfg["selection"],
        corpus=cfg["corpus"],
        bank_a=d.BANK_A,
        previous=d.ORIGINAL,
        formal=len(original["qualification"]),
    )
    ref = d.save(store, "bank-b.json.gz", d.packed(result))
    d.save(store, "bank-b.json", encode(ref))
    return ref


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("month")
    parser.add_argument("output", type=Path)
    parser.add_argument("--limit", type=int, default=8192)
    a = parser.parse_args()
    a.output.write_bytes(d.packed(coordinates(a.archive, a.sha256, a.month, a.limit)))
