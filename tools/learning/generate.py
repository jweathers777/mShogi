"""Generate one deterministic trajectory per opening, then split on observable inputs."""
import collections
import itertools
import sqlite3
import sys
import tempfile
import zlib
from pathlib import Path

from tools.experiments.core import decode, digest, encode, file_hash
from .assets import KINDS, PARTS, SCHEMA, Shards, ancestry, install


def partition(family):
    bucket = int(digest(family.encode())[:16], 16) % 10
    return 'test' if bucket == 0 else 'validation' if bucket == 1 else 'train'


def input_key(inputs):
    return bytes.fromhex(digest(encode(inputs)))


def position(opening):
    # Known catalog metadata never changes the native root. Reject other fields
    # rather than interpreting a foreign position or a match envelope as the standard start.
    fields = {'fen', 'record', 'root_fen', 'moves'}
    extra = opening.keys() - fields - {'id', 'family', 'group', 'name', 'screen_score'}
    if extra:
        raise ValueError(f'unsupported opening fields: {sorted(extra)}')
    return {k:v for k,v in opening.items() if k in fields}


def register_game(ids, roots, opening_id, family, key):
    part = partition(family)
    if ids.setdefault(opening_id, (family, key)) != (family, key):
        raise ValueError(f'opening ID changed root or family: {opening_id}')
    if roots.setdefault(key, part) != part:
        raise ValueError(f'opening root assigned to different splits: {opening_id}')


def catalog(path, profile):
    data = decode(path.read_bytes())
    if data.get('profile', profile) != profile:
        raise ValueError(f'wrong opening profile in {path}')
    rows = data.pop('openings')
    if not rows or len({row['id'] for row in rows}) != len(rows):
        raise ValueError('expected nonempty opening catalog with unique IDs')
    for row in rows:
        family = row.get('family') or row.get('group') or row['id']
        if not isinstance(family, str) or not family or not isinstance(row['id'], str) or not row['id']:
            raise ValueError('expected nonempty opening ID and family')
        row['family'] = family
    return rows, {'sha256': file_hash(path), 'metadata': data}


def batches(rows, size):
    it = iter(rows)
    while batch := list(itertools.islice(it, size)):
        yield batch


def split_samples(db, writers, counts):
    # Each candidate is staged once. Remove *all* copies of an input found in
    # multiple current splits. The minimum insertion ID selects the first
    # observation within a single split, independently of labels.
    db.execute('create index by_input on candidates(identity)')
    query = """select min(seq) as first_row, count(*) as copies, count(distinct part) as parts from candidates group by identity"""
    db.execute(f'create temp table groups as {query}')
    counts['cross_split'] = db.execute('select coalesce(sum(copies),0) from groups where parts>1').fetchone()[0]
    counts['within_split'] = db.execute('select coalesce(sum(copies-1),0) from groups where parts=1').fetchone()[0]
    for part, raw in db.execute('select part, row from candidates join groups on seq = first_row where parts=1 order by seq'):
        writers[part].add(decode(raw))
        counts[part] += 1


def generate(root, opening_path, reserved_path, settings, seed, parents=(), parent_generation=None, batch_size=8, *, game_batches=None):
    import mshogi_learning as native
    if batch_size < 1 or not 0 <= seed < 2**64:
        raise ValueError('expected a positive batch size and an unsigned 64-bit seed')
    if native.REVISION.endswith('-dirty'):
        raise ValueError('build the native binding from committed source to identify the teacher')
    parents = sorted(set(parents))
    openings, origin = catalog(opening_path, native.PROFILE)
    reserved, reservation = catalog(reserved_path, native.PROFILE)
    root.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        staging = Path(folder)
        db = sqlite3.connect(staging / 'inputs.sqlite')
        try:
            return build(db, staging, root, native, openings, reserved, origin, reservation, settings,
                         seed, parents, parent_generation, batch_size, game_batches)
        finally:
            db.close()


def build(db, staging, root, native, openings, reserved, origin, reservation, settings, seed,
          parents, parent_generation, batch_size, game_batches=None):
    writers = {kind: Shards(staging, kind) for kind in KINDS}
    counts = collections.Counter()
    skips = collections.Counter()
    db.executescript("""
        create table inherited(identity blob primary key, part text not null);
        create table candidates(seq integer primary key, identity blob, part text, row blob);
    """)
    reserved_families, reserved_inputs, reserved_ids = set(), set(), set()
    known_ids, known_roots = {}, {}
    for batch in batches(reserved, batch_size):
        for row, inputs in zip(batch, native.encode_roots([position(row) for row in batch]), strict=True):
            reserved_ids.add(row['id'])
            reserved_families.add(row['family'])
            reserved_inputs.add(input_key(inputs))
            writers['reserved'].add({'opening': row, 'input': inputs})
    lineage = list(ancestry(root, parents))
    for dataset in lineage:
        m = dataset.manifest
        if (m['game'], m['profile'], m['encoding']) != (native.GAME, native.PROFILE, native.FEATURES):
            raise ValueError('incompatible parent dataset')
        for row in dataset.rows('reserved'):
            reserved_ids.add(row['opening']['id'])
            reserved_families.add(row['opening']['family'])
            reserved_inputs.add(input_key(row['input']))
    for dataset in lineage:
        for game in dataset.rows('games'):
            key = game['root_input_sha256']
            if (game['opening_id'] in reserved_ids or game['family'] in reserved_families
                    or bytes.fromhex(key) in reserved_inputs):
                raise ValueError('qualification reservation overlaps a parent game')
            register_game(known_ids, known_roots, game['opening_id'], game['family'], key)
        for part in PARTS:
            for row in dataset.rows(part):
                identity = input_key(row['inputs'])
                if identity in reserved_inputs:
                    raise ValueError('qualification reservation overlaps a parent sample')
                try:
                    db.execute('insert into inherited values (?,?)', (identity, part))
                except sqlite3.IntegrityError as exc:
                    raise ValueError('parents contain duplicate inputs; use a single compatible lineage') from exc

    for batch in batches(openings, batch_size):
        allowed = []
        seeds = []
        keys = []
        for opening, inputs in zip(batch, native.encode_roots([position(row) for row in batch]), strict=True):
            writers['openings'].add(opening)
            key = input_key(inputs)
            if opening['id'] in reserved_ids or opening['family'] in reserved_families or key in reserved_inputs:
                counts['reserved_openings'] += 1
                continue
            register_game(known_ids, known_roots, opening['id'], opening['family'], key.hex())
            allowed.append(opening)
            keys.append(key.hex())
            seeds.append(int(digest(encode([seed, opening['id']]))[:16], 16))
        # Parallel workers can supply their verified original games in catalog
        # order. Reservations, ancestry and deduplication still run globally.
        games = (native.generate_games([position(row) for row in allowed], seeds, settings)
                 if game_batches is None else game_batches(allowed, seeds))
        for opening, game, game_seed, key in zip(allowed, games, seeds, keys, strict=True):
            family = opening['family']
            part = partition(family)
            samples = game.pop('samples')
            game.update(opening_id=opening['id'], family=family, seed=game_seed, root_input_sha256=key)
            game['selected_plies'] = [s['ply'] for s in samples]
            writers['games'].add(game)
            counts['games'] += 1
            counts['concluded' if game['outcome'] is not None else 'unfinished'] += 1
            counts['plies'] += len(game['moves'])
            counts['fallback_plies'] += len(game['fallback_plies'])
            counts['play_nodes'] += sum(work[1] for work in game['play_work'])
            counts['teacher_nodes'] += sum(work[2] for work in game['teacher_work'])
            skips.update(game['skips'])
            for sample in samples:
                counts['eligible_samples'] += 1
                identity = input_key(sample['inputs'])
                if identity in reserved_inputs:
                    counts['reserved_samples'] += 1
                elif db.execute('select 1 from inherited where identity=?', (identity,)).fetchone():
                    counts['parent_duplicates'] += 1
                else:
                    sample.update(game_id=opening['id'], family=family)
                    db.execute('insert into candidates(identity,part,row) values (?,?,?)',
                               (identity, part, encode(sample)))
    split_samples(db, writers, counts)
    manifest = dict(schema=SCHEMA, game=native.GAME, profile=native.PROFILE, encoding=native.FEATURES,
                    parents=parents, parent_generation=parent_generation,
                    engine_revision=native.REVISION, evaluator=native.EVALUATOR, search=native.SEARCH,
                    generator_sha256={p.name: file_hash(p) for p in (Path(__file__), Path(__file__).with_name('assets.py'))},
                    python=sys.version.split()[0], zlib=zlib.ZLIB_RUNTIME_VERSION, seed=seed, settings=settings,
                    threads_per_game=1, engine_state='fresh per play and teacher root', openings=origin,
                    qualification=reservation, counts=dict(counts), skips=dict(skips),
                    shards={kind: writer.flush() for kind, writer in writers.items()})
    return install(staging, root, manifest)
