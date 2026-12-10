"""Content-addressed, immutable training datasets. The manifest is the commit point."""
import gzip
import io
import os
import re
from pathlib import Path

from tools.experiments.core import decode, digest, encode, file_hash
from tools.experiments.gcp import GCSStore

SCHEMA = 'mshogi.learning.dataset.v1'
PARTS = ('train', 'validation', 'test')
KINDS = ('openings', 'reserved', 'games', *PARTS)
LIMIT = 128 * 1024 * 1024
SHARD_BYTES = 8 * 1024 * 1024
BUCKET = 'gs://mshogi-experiments-216675633801/learning'


def checked_id(value):
    if not isinstance(value, str) or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('expected a SHA-256 dataset ID')
    return value


def checked_manifest(data, dataset_id):
    if digest(data) != checked_id(dataset_id):
        raise ValueError('dataset manifest checksum mismatch')
    m = decode(data)
    if m['schema'] != SCHEMA or set(m['shards']) != set(KINDS):
        raise ValueError('unsupported dataset format')
    for kind, shards in m['shards'].items():
        for i, shard in enumerate(shards):
            if (shard['name'] != f'{kind}-{i:06}.jsonl.gz' or not 0 < shard['bytes'] <= LIMIT
                    or not shard['rows'] > 0):
                raise ValueError('invalid shard descriptor')
            checked_id(shard['sha256'])
    for parent in m['parents']:
        checked_id(parent)
    return m


class Shards:
    """Bound memory and object size by rotating at a raw JSON byte count."""
    def __init__(self, path, kind, target=SHARD_BYTES):
        self.path, self.kind, self.target = path, kind, target
        self.raw = io.BytesIO()
        self.rows = 0
        self.files = []

    def add(self, row):
        data = encode(row)
        if len(data) > self.target:
            raise ValueError('row exceeds shard size')
        if self.raw.tell() + len(data) > self.target:
            self.flush()
        self.raw.write(data)
        self.rows += 1

    def flush(self):
        if self.rows:
            name = f'{self.kind}-{len(self.files):06}.jsonl.gz'
            path = self.path / name
            with path.open('xb') as stream:
                with gzip.GzipFile(filename='', fileobj=stream, mode='wb', compresslevel=6, mtime=0) as gz:
                    gz.write(self.raw.getbuffer())
            size = path.stat().st_size
            if size > LIMIT:
                raise ValueError('compressed shard exceeds object limit')
            self.files.append(dict(name=name, rows=self.rows, bytes=size, sha256=file_hash(path)))
            self.raw = io.BytesIO()
            self.rows = 0
        return self.files


def install_file(source, dest):
    """Both paths reside on one filesystem; publish only a complete file."""
    try:
        os.link(source, dest)
    except FileExistsError:
        if file_hash(source) != file_hash(dest):
            raise ValueError(f'conflicting local asset {dest}')


def install(staging, root, manifest):
    data = encode(manifest)
    dataset_id = digest(data)
    checked_manifest(data, dataset_id)
    (staging / 'manifest.json').write_bytes(data)
    dest = root / dataset_id
    dest.mkdir(exist_ok=True)
    for shards in manifest['shards'].values():
        for shard in shards:
            name = shard['name']
            install_file(staging / name, dest / name)
    install_file(staging / 'manifest.json', dest / 'manifest.json')
    return dataset_id


class Dataset:
    def __init__(self, root, dataset_id):
        self.id = checked_id(dataset_id)
        self.path = root / self.id
        self.manifest = checked_manifest((self.path / 'manifest.json').read_bytes(), self.id)

    def rows(self, kind):
        """Read a verified shard at a time; split rows need no engine or Python binding."""
        for shard in self.manifest['shards'][kind]:
            data = (self.path / shard['name']).read_bytes()
            yield from shard_rows(shard, data)


def shard_rows(shard, data):
    """Read verified rows from one local or remote split shard."""
    if len(data) != shard['bytes'] or digest(data) != shard['sha256']:
        raise ValueError(f"shard checksum mismatch: {shard['name']}")
    count = 0
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
        for line in stream:
            count += 1
            yield decode(line)
    if count != shard['rows']:
        raise ValueError('shard row count mismatch')


def ancestry(root, ids):
    seen = set()
    def visit(dataset_id):
        if dataset_id not in seen:
            seen.add(dataset_id)
            dataset = Dataset(root, dataset_id)
            for parent in dataset.manifest['parents']:
                yield from visit(parent)
            yield dataset
    for dataset_id in ids:
        yield from visit(dataset_id)


def cloud(game, profile):
    for name in (game, profile):
        if not re.fullmatch('[a-z0-9][a-z0-9.-]*', name):
            raise ValueError('invalid game or profile')
    return GCSStore(f'{BUCKET}/{game}/{profile}/datasets')


def publish(root, dataset_id, store):
    for dataset in ancestry(root, [dataset_id]):
        for kind in KINDS:
            for shard in dataset.manifest['shards'][kind]:
                data = (dataset.path / shard['name']).read_bytes()
                if digest(data) != shard['sha256']:
                    raise ValueError('local shard checksum mismatch')
                put(store, f"{dataset.id}/{shard['name']}", data)
        data = (dataset.path / 'manifest.json').read_bytes()
        checked_manifest(data, dataset.id)
        put(store, f'{dataset.id}/manifest.json', data)


def put(store, key, data):
    if not store.put(key, data) and store.get(key) != data:
        raise ValueError(f'conflicting immutable object {key}')


def fetch(root, dataset_id, store):
    from tempfile import TemporaryDirectory
    root.mkdir(parents=True, exist_ok=True)
    seen = set()
    def retrieve(identity):
        if checked_id(identity) in seen:
            return
        seen.add(identity)
        data = store.get(f'{identity}/manifest.json')
        manifest = checked_manifest(data, identity)
        for parent in manifest['parents']:
            retrieve(parent)
        with TemporaryDirectory(dir=root) as folder:
            staging = Path(folder)
            for shards in manifest['shards'].values():
                for shard in shards:
                    payload = store.get(f"{identity}/{shard['name']}")
                    if len(payload) != shard['bytes'] or digest(payload) != shard['sha256']:
                        raise ValueError('downloaded shard checksum mismatch')
                    (staging / shard['name']).write_bytes(payload)
            if install(staging, root, manifest) != identity:
                raise ValueError('noncanonical manifest')
    retrieve(dataset_id)
