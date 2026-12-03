"""Immutable checkpoints, model exports and generation records."""
import io
import re
import tempfile
from pathlib import Path

import torch

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import GCSStore
from .assets import BUCKET, LIMIT, checked_id, install_file, put
from .network import ENCODING, GAME, PROFILE, VERSION, read_model

SCHEMA = 'mshogi.learning.asset.v1'
URI = f'{BUCKET}/{GAME}/{PROFILE}'


def store():
    return GCSStore(URI)


def _manifest(metadata, files):
    return encode(dict(schema=SCHEMA, metadata=metadata, files={
        name: dict(sha256=digest(data), bytes=len(data)) for name, data in files.items()}))


def _publish(root, key, metadata, files, remote=None):
    """Publish the manifest last. An interrupted writer may leave only payloads."""
    manifest = _manifest(metadata, files)
    path = root / key
    path.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path) as staging:
        for name, data in (*files.items(), ('manifest.json', manifest)):
            if len(data) > LIMIT:
                raise ValueError(f'asset exceeds object limit: {name}')
            temp = Path(staging) / name
            temp.write_bytes(data)
            if remote is not None:
                put(remote, f'{key}/{name}', data)
            install_file(temp, path / name)


def _read(root, key, remote=None, *, identity=None, expected_files=()):
    def load(name):
        if remote is not None:
            return remote.get(f'{key}/{name}')
        return (root / key / name).read_bytes()

    raw = load('manifest.json')
    manifest = decode(raw)
    if identity is not None and digest(raw) != identity:
        raise ValueError('asset manifest checksum mismatch')
    if manifest['schema'] != SCHEMA or encode(manifest) != raw:
        raise ValueError('unsupported asset manifest')
    metadata = manifest['metadata']
    if callable(expected_files):
        expected_files = expected_files(metadata)
    if set(manifest['files']) != set(expected_files):
        raise ValueError('unexpected asset files')
    files = {}
    for name in expected_files:
        entry = manifest['files'][name]
        data = load(name)
        if not 0 <= entry['bytes'] <= LIMIT or len(data) != entry['bytes'] or digest(data) != entry['sha256']:
            raise ValueError(f'asset checksum mismatch: {name}')
        files[name] = data
    if remote is not None:
        _publish(root, key, metadata, files)
    return metadata, files


def _checkpoint_key(training_id, step):
    if type(step) is not int or step < 1:
        raise ValueError('checkpoint step must be positive')
    return f'checkpoints/{checked_id(training_id)}/{step}'


def save_checkpoint(root, spec, state, remote=None):
    training_id = digest(encode(spec))
    step = state['step']
    buffer = io.BytesIO()
    torch.save(state, buffer)
    data = buffer.getvalue()
    state_id = digest(data)
    key = _checkpoint_key(training_id, step)
    metadata = dict(training_id=training_id, step=step, training=spec, state_sha256=state_id)
    try:
        _publish(root, key, metadata, {f'state-{state_id}.pt': data}, remote)
    except ValueError as conflict:
        # A concurrent retry can serialize the same logical state differently.
        try:
            _, published = read_checkpoint(root, training_id, step, remote)
        except FileNotFoundError:
            raise conflict from None
        if not _same_state(state, published):
            raise


def _same_state(left, right):
    if isinstance(left, torch.Tensor):
        return isinstance(right, torch.Tensor) and left.dtype == right.dtype and torch.equal(left, right)
    if isinstance(left, dict):
        return (isinstance(right, dict) and left.keys() == right.keys()
                and all(_same_state(value, right[key]) for key, value in left.items()))
    if isinstance(left, (list, tuple)):
        return (type(left) is type(right) and len(left) == len(right)
                and all(_same_state(x, y) for x, y in zip(left, right)))
    return left == right


def read_checkpoint(root, training_id, step, remote=None):
    def state_file(metadata):
        return (f"state-{checked_id(metadata['state_sha256'])}.pt",)

    metadata, files = _read(root, _checkpoint_key(training_id, step), remote, expected_files=state_file)
    if (metadata['training_id'] != training_id or digest(encode(metadata['training'])) != training_id
            or metadata['step'] != step):
        raise ValueError('checkpoint identity mismatch')
    data, = files.values()
    if digest(data) != metadata['state_sha256']:
        raise ValueError('checkpoint checksum mismatch')
    state = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
    if state['step'] != step:
        raise ValueError('checkpoint cursor mismatch')
    return metadata['training'], state


def latest_checkpoint(root, training_id, remote=None):
    prefix = f'checkpoints/{checked_id(training_id)}/'
    manifests = (remote.list(prefix) if remote is not None else
                 [f'{prefix}{p.parent.name}/manifest.json' for p in (root / prefix).glob('*/manifest.json')])
    steps = (re.fullmatch(re.escape(prefix) + r'([1-9][0-9]*)/manifest\.json', key) for key in manifests)
    return max((int(match[1]) for match in steps if match), default=None)


def save_model(root, data, training, selection, remote=None):
    rows, _, _, _ = read_model(data)
    model_id = digest(data)
    key = f'models/{model_id}'
    metadata = dict(model_sha256=model_id, encoding=ENCODING, profile=PROFILE, format=VERSION,
                    features=rows.shape[0], width=rows.shape[1])
    _publish(root, key, metadata, {'model.nnue': data}, remote)
    ancestry = dict(model_sha256=model_id, training=training, selection=selection)
    export_id = digest(_manifest(ancestry, {}))
    _publish(root, f'{key}/exports/{export_id}', ancestry, {}, remote)
    return model_id, export_id


def read_model_export(root, model_id, export_id, remote=None):
    key = f'models/{checked_id(model_id)}'
    provenance, _ = _read(root, f'{key}/exports/{checked_id(export_id)}', remote, identity=export_id)
    metadata, files = _read(root, key, remote, expected_files=('model.nnue',))
    data = files['model.nnue']
    if digest(data) != model_id or metadata['model_sha256'] != model_id or provenance['model_sha256'] != model_id:
        raise ValueError('model identity mismatch')
    read_model(data)
    return provenance, data


def _generation_files(record):
    return ('engine.bin',) if record['status'] == 'baseline' else ()


def _validate_generation(record):
    if set(record) != {'status', 'engine_revision', 'parent_generation', 'candidate_generation',
                      'model', 'datasets', 'settings', 'match'}:
        raise ValueError('invalid generation record fields')
    if not isinstance(record['engine_revision'], str) or not re.fullmatch('[0-9a-f]{40}', record['engine_revision']):
        raise ValueError('expected a full engine revision')
    if not isinstance(record['settings'], dict):
        raise ValueError('generation settings must be an object')
    if not isinstance(record['datasets'], list):
        raise ValueError('generation datasets must be a list')
    for value in record['datasets']:
        checked_id(value)
    if record['parent_generation'] is not None:
        checked_id(record['parent_generation'])
    if record['status'] == 'baseline':
        if any(record[key] is not None for key in ('parent_generation', 'candidate_generation', 'model', 'match')):
            raise ValueError('a classical baseline has no parent, candidate, model or match')
        return
    if record['status'] not in ('candidate', 'qualified'):
        raise ValueError('unknown generation status')
    if record['parent_generation'] is None:
        raise ValueError('learned generations must identify their parent generation')
    model = record['model']
    if not isinstance(model, dict) or set(model) != {'sha256', 'export_id'}:
        raise ValueError('generation must identify its model export')
    checked_id(model['sha256'])
    checked_id(model['export_id'])
    if record['status'] == 'qualified':
        checked_id(record['candidate_generation'])
        if not isinstance(record['match'], dict) or not record['match']:
            raise ValueError('qualification needs a match result')
    elif record['candidate_generation'] is not None or record['match'] is not None:
        raise ValueError('a candidate has no qualification result')


def save_generation(root, record, engine=None, remote=None):
    _validate_generation(record)
    if (engine is not None) != bool(_generation_files(record)) or engine == b'':
        raise ValueError('a frozen executable is required for a classical baseline')
    if record['status'] != 'baseline':
        model = record['model']
        provenance, _ = read_model_export(root, model['sha256'], model['export_id'], remote)
        training = provenance['training']
        if record['datasets'] != training['datasets'] or record['parent_generation'] != training['config']['parent_generation']:
            raise ValueError('generation ancestry differs from the model export')
    if record['parent_generation'] is not None:
        read_generation(root, record['parent_generation'], remote)
    if record['status'] == 'qualified':
        candidate = read_generation(root, record['candidate_generation'], remote)
        fields = ('engine_revision', 'parent_generation', 'model', 'datasets', 'settings')
        if candidate['status'] != 'candidate' or any(candidate[field] != record[field] for field in fields):
            raise ValueError('qualification differs from its candidate generation')
    files = {'engine.bin': engine} if engine is not None else {}
    identity = digest(_manifest(record, files))
    _publish(root, f'generations/{identity}', record, files, remote)
    return identity


def read_generation(root, identity, remote=None):
    key = f'generations/{checked_id(identity)}'
    record, _ = _read(root, key, remote, identity=identity, expected_files=_generation_files)
    _validate_generation(record)
    return record
