"""Reserve the move diagnostic and derive ordered training histories from the frozen corpus."""

from collections import Counter, defaultdict, deque
import gzip

from tools.experiments.core import decode, digest, encode
from tools.learning import assets, generate, network
from . import catalog, convergence, generation

PREFIX = "pv-ranking-v1/verified"
ORDER_NAMESPACE = "pv-ranking-v1/verified"
PRIOR_SUCCESSORS = "aedf24488ef36992f789df6724526531684d4e383accfb28481170e5b8cb29d0"
MODEL = "4ae35a0098d2148f76d62160fde62bb94a7f5b24b33bed97bb3e907264d0ffda"
CANDIDATE = "cv-" + MODEL[:16]
ORIGINAL = "30eb44aeb7e81421f1a2aacc91a7c1adb689abed4b05f6fc92c9b7a701ed8cd2"
BANK_A = "497719f8b6267baa7fcd464a76c65ee956ef6285b8cfac480a94dca683a666aa"
TRAIN, MONITOR, PROTECTED, SEALED = 1, 2, 4, 8
SHARD = 64
MAX_ATTEMPTS = 32768
TARGET = 8192


def rank(*values):
    return digest(encode([ORDER_NAMESPACE, *values]))


def prior_successors(store):
    rows = decode(
        fetch(
            store, dict(key=PREFIX + "/prior-successors.json", sha256=PRIOR_SUCCESSORS)
        )
    )
    if len(set(rows["inputs"])) != 444:
        raise ValueError("previous successor protection differs")
    return set(rows["inputs"])


def data_role(family):
    if generate.partition(family) != "train":
        return SEALED if generate.partition(family) == "test" else PROTECTED
    return MONITOR if int(rank("monitor", family)[:16], 16) % 10 == 0 else TRAIN


def save(store, name, raw):
    key = f"{PREFIX}/{name}"
    assets.put(store, key, raw)
    return dict(key=key, sha256=digest(raw))


def fetch(store, ref):
    raw = store.get(ref["key"])
    if digest(raw) != ref["sha256"]:
        raise ValueError(f"source digest mismatch: {ref['key']}")
    return raw


def packed(value):
    return gzip.compress(encode(value), compresslevel=3, mtime=0)


def verified_rows(remote, manifest, identity, part):
    if part not in ("train", "validation", "games"):
        raise ValueError("unapproved learning data partition")
    for shard in manifest["shards"][part]:
        raw = remote.get(f"{identity}/{shard['name']}")
        lines = gzip.decompress(raw).splitlines()
        if (len(raw), digest(raw), len(lines)) != (
            shard["bytes"],
            shard["sha256"],
            shard["rows"],
        ):
            raise ValueError("damaged source shard")
        for line in lines:
            yield decode(line)


def lineage(remote):
    sources = {}

    def visit(identity):
        if identity in sources:
            return
        manifest = assets.checked_manifest(
            remote.get(identity + "/manifest.json"), identity
        )
        for parent in manifest["parents"]:
            visit(parent)
        sources[identity] = manifest

    visit(convergence.DATASET)
    return sources


def reservations(store):
    old = generation.load_catalog(
        store, dict(openings_key="openings-extension.json.gz", openings_sha256=ORIGINAL)
    )
    a = generation.load_catalog(
        store,
        dict(
            openings_key="convergence-v1/fresh-openings-v2.json.gz",
            openings_sha256=BANK_A,
        ),
    )
    panel = decode(store.get("convergence-v1/move-panel.json"))
    if (
        len(old["starts"]),
        len(old["qualification"]),
        len(a["development"]),
        len(panel),
    ) != (32768, 3600, 416, 256):
        raise ValueError("incomplete prior reservations")
    reserved = [
        r
        for key in ("qualification", "development", "performance", "exposed")
        for r in old[key]
    ]
    reserved += a["development"] + panel + catalog.tactical_roots()
    catalog.annotate(reserved)
    families = {r["family"] for r in reserved}
    keys = {bytes.fromhex(r[k]) for r in reserved for k in ("root", "prefix")}
    # Include every earlier match/start prefix as in the feasibility audit.
    catalog.annotate(old["starts"])
    keys.update(bytes.fromhex(r[k]) for r in old["starts"] for k in ("root", "prefix"))
    return {r["id"]: r for r in old["starts"]}, families, keys


def selection_order(rows):
    by_source = {"book": defaultdict(list), "legal": defaultdict(list)}
    for row in rows:
        by_source[row["source"]][row["family"]].append(row)
    queues = {}
    for source, groups in by_source.items():
        queues[source] = deque(
            deque(
                sorted(groups[f], key=lambda r: rank("history", r["id"], r["ply"]))[:24]
            )
            for f in sorted(groups, key=lambda x: rank("family", x))
        )
    taken = Counter()
    for n in range(MAX_ATTEMPTS):
        # A balanced fractional accumulator spreads 91 book roots over each 192.
        source = "book" if ((n + 1) * 91 // 192 > n * 91 // 192) else "legal"
        queue = queues[source] or queues["legal" if source == "book" else "book"]
        while queue and taken[queue[0][0]["family"]] >= 24:
            queue.popleft()
        if not queue:
            queue = queues["legal" if source == "book" else "book"]
            while queue and taken[queue[0][0]["family"]] >= 24:
                queue.popleft()
        if not queue:
            break
        family = queue.popleft()
        row = family.popleft()
        taken[row["family"]] += 1
        yield row
        if family:
            queue.append(family)


def prepare(store, cfg):
    import mshogi_learning as native

    starts, excluded, banned = reservations(store)
    roles = {k: PROTECTED for k in banned}
    remote = assets.cloud(network.GAME, network.PROFILE)
    sources = lineage(remote)
    candidates, diagnostics, seen = [], {}, set()
    for identity, manifest in sources.items():
        retained = defaultdict(dict)
        for part in ("train", "validation"):
            for row in verified_rows(remote, manifest, identity, part):
                family, name, ply = row["family"], row["game_id"], row["ply"]
                if (
                    starts[name]["family"] != family
                    or generate.partition(family) != part
                ):
                    raise ValueError("scalar source family mismatch")
                retained[name][ply] = generate.input_key(row["inputs"])
        for game in verified_rows(remote, manifest, identity, "games"):
            name, family = game["opening_id"], game["family"]
            opening = starts[name]
            if (
                name in seen
                or opening["family"] != family
                or game["root_input_sha256"] != opening["root"]
            ):
                raise ValueError("original game identity mismatch")
            seen.add(name)
            group = PROTECTED if family in excluded else data_role(family)
            # Only structural fields of original games are projected, including sealed families.
            moves = game["moves"]
            indices = game["selected_plies"]
            histories = [dict(moves=opening["moves"] + moves[:ply]) for ply in indices]
            keys = catalog.identities(histories)
            thirds = {}
            for ply, history, hx in zip(indices, histories, keys, strict=True):
                key = bytes.fromhex(hx)
                roles[key] = roles.get(key, 0) | group
                if ply not in retained[name]:
                    continue
                if retained[name].pop(ply) != key:
                    raise ValueError("retained scalar input differs from native replay")
                if family in excluded or key in banned or ply >= len(moves):
                    continue
                source = name.split("-")[0]
                r = dict(
                    id=name,
                    family=family,
                    ply=ply,
                    moves=history["moves"],
                    played=moves[ply],
                    source=source,
                    role=group,
                    root=hx,
                    dataset=identity,
                )
                order = rank("ply", name, ply)
                if group == PROTECTED:
                    if generate.partition(family) != "validation":
                        raise ValueError("unexpected retained protected example")
                    if family not in diagnostics or diagnostics[family][0] > order:
                        diagnostics[family] = (order, r)
                else:
                    third = 3 * ply // len(moves)
                    if third not in thirds or thirds[third][0] > order:
                        thirds[third] = order, r
            if retained.pop(name, {}):
                raise ValueError("scalar row absent from original game")
            candidates.extend(r for _, r in thirds.values())
        if retained:
            raise ValueError("scalar game absent from source")
    if set(starts) != seen:
        raise ValueError("original game coverage differs")
    pools = {
        s: sorted(
            (
                r
                for _, r in diagnostics.values()
                if r["source"] == s and roles[bytes.fromhex(r["root"])] == PROTECTED
            ),
            key=lambda r: rank("diagnostic", r["family"]),
        )
        for s in ("book", "legal")
    }
    books = min(243, len(pools["book"]))
    panel = pools["book"][:books] + pools["legal"][: 512 - books]
    if len(panel) != 512 or len({r["root"] for r in panel}) != 512:
        raise ValueError("insufficient distinct validation histories")
    ordered = list(
        selection_order(
            r for r in candidates if roles[bytes.fromhex(r["root"])] == r["role"]
        )
    )
    refs = [
        save(store, f"ordered/{i:05}.json.gz", packed(ordered[i : i + SHARD]))
        for i in range(0, len(ordered), SHARD)
    ]
    aliases = b"".join(k + bytes([v]) for k, v in sorted(roles.items()))
    result = dict(
        dataset=convergence.DATASET,
        model=MODEL,
        catalog=ORIGINAL,
        bank_a=BANK_A,
        sources=list(sources),
        excluded_families=sorted(excluded),
        panel=save(store, "diagnostic.json.gz", packed(panel)),
        aliases=save(store, "aliases.bin.gz", gzip.compress(aliases, mtime=0)),
        shards=refs,
        attempts=len(ordered),
        diagnostic_book=books,
        diagnostic_legal=512 - books,
        original_inputs=len(roles),
        original_games=len(seen),
    )
    save(store, "reservation.json", encode(result))
    return {k: v for k, v in result.items() if k != "shards"}
