"""Deterministic CPU training on a versioned Chess dataset lineage."""
import array
import math
import platform
from pathlib import Path

import torch

from tools.experiments.core import digest, encode, file_hash
from . import assets, lifecycle
from .network import ENCODING, FEATURES, GAME, MAX_PIECES, MAX_WIDTH, PROFILE, make_network, export

SCHEMA = 'mshogi.learning.training.v1'
DEFAULTS = dict(outcome_weight=0.25, learning_rate=0.001, patience=0, checkpoint_batches=0,
                parent_generation=None, parent_model=None, validation_dataset=None,
                topology="linear", defer_test=False, initialize_from=None)
LOG_ODDS_PER_CP = math.log(10) * 0.95 / 400


def configuration(raw):
    fields = {'dataset', 'seed', 'batch_size', 'epochs', 'threads', 'width'}
    if not isinstance(raw, dict) or set(raw) - (fields | DEFAULTS.keys()) or not fields <= raw.keys():
        raise ValueError(f'configuration requires {", ".join(sorted(fields))}; unknown fields are errors')
    config = DEFAULTS | raw
    for name, low, high in [('seed', 0, (1 << 63) - 1), ('batch_size', 1, (1 << 31) - 1),
                            ('epochs', 1, (1 << 31) - 1), ('threads', 1, 1024), ('width', 1, MAX_WIDTH),
                            ('patience', 0, config['epochs']), ('checkpoint_batches', 0, (1 << 31) - 1)]:
        value = config[name]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f'invalid {name}')
    for name, low, high in [('outcome_weight', 0, 1), ('learning_rate', 0, 1)]:
        value = config[name]
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f'invalid {name}')
    if config['learning_rate'] == 0:
        raise ValueError('learning_rate must be positive')
    for name in ('dataset', 'parent_generation', 'parent_model'):
        if name == 'dataset' or config[name] is not None:
            assets.checked_id(config[name])
    if config['parent_model'] is not None and config['parent_generation'] is None:
        raise ValueError('a parent model needs its generation ID')
    if config['topology'] not in ('linear','residual8') or type(config['defer_test']) is not bool:
        raise ValueError('invalid model topology or test selection')
    if config['topology'] == 'residual8' and not config['defer_test']:
        raise ValueError('experimental nonlinear comparison requires deferred test access')
    if config['validation_dataset'] is not None:
        assets.checked_id(config['validation_dataset'])
    initial = config['initialize_from']
    if initial is not None:
        if not isinstance(initial, dict) or set(initial) != {'training_id','step'}:
            raise ValueError('initialization requires an identified model checkpoint')
        assets.checked_id(initial['training_id'])
        if type(initial['step']) is not int or initial['step'] < 1:
            raise ValueError('invalid initialization step')
    return config


def training_spec(config, datasets):
    folder = Path(__file__).parent
    sources = ('assets.py', 'lifecycle.py', 'network.py', 'trainer.py', 'uv.lock')
    return dict(schema=SCHEMA, config=config, datasets=[data.id for data in datasets],
                game=GAME, profile=PROFILE, encoding=ENCODING,
                source_sha256={name: file_hash(folder / name) for name in sources},
                runtime=dict(python=platform.python_version(), system=platform.system(),
                             machine=platform.machine(), torch=str(torch.__version__),
                             torch_build=torch.__config__.show(), cpu=torch.backends.cpu.get_cpu_capability()))


def dataset_lineage(root, config):
    datasets = list(assets.ancestry(root, [config['dataset']]))
    for dataset in datasets:
        manifest = dataset.manifest
        if (manifest['game'], manifest['profile'], manifest['encoding']) != (GAME, PROFILE, ENCODING):
            raise ValueError('dataset game, rules profile or encoding differs from the trainer')
    teacher = datasets[-1].manifest.get('parent_generation')
    if teacher is not None and teacher != config['parent_generation']:
        raise ValueError('training parent generation differs from the dataset producing generation')
    return datasets


def _soft_labels(cp):
    return (cp * LOG_ODDS_PER_CP).sigmoid()


def load_split(datasets, part, outcome_weight):
    """Use compact signed 16-bit indices; 768 is the zero embedding padding row."""
    positions = array.array('h')
    teacher, outcome = array.array('f'), array.array('f')
    padding = [FEATURES] * MAX_PIECES
    for dataset in datasets:
        for row in dataset.rows(part):
            mover, other = row['inputs']
            if not 0 < len(mover) == len(other) <= MAX_PIECES:
                raise ValueError('invalid sparse input length')
            for indices in (mover, other):
                if (any(type(i) is not int or not 0 <= i < FEATURES for i in indices)
                        or any(a >= b for a, b in zip(indices, indices[1:]))):
                    raise ValueError('inputs must be sorted, unique feature indices')
                positions.extend(indices)
                positions.extend(padding[len(indices):])
            cp, result = row['teacher_cp'], row['result_to_move']
            if type(cp) is not int or result not in (0, 0.5, 1):
                raise ValueError('invalid training labels')
            teacher.append(cp)
            outcome.append(result)
    if not teacher:
        raise ValueError(f'{part} split is empty')
    inputs = torch.frombuffer(positions, dtype=torch.int16).reshape(-1, 2, MAX_PIECES)
    expected = ((1 - outcome_weight) * _soft_labels(torch.frombuffer(teacher, dtype=torch.float32))
                + outcome_weight * torch.frombuffer(outcome, dtype=torch.float32))
    return inputs, expected


def _loss(model, inputs, targets):
    return (_soft_labels(model(inputs)) - targets).square()


@torch.no_grad()
def _evaluate(model, split, batch_size):
    inputs, targets = split
    total = sum(float(_loss(model, x, y).sum(dtype=torch.float64))
                for x, y in zip(inputs.split(batch_size), targets.split(batch_size), strict=True))
    return total / len(targets)


def update_batch(model, optimizer, inputs, targets):
    """Update a single batch with the same bounded network used by all continuations."""
    optimizer.zero_grad(set_to_none=True)
    loss = _loss(model, inputs, targets).mean()
    loss.backward()
    optimizer.step()
    model.constrain()
    return loss.detach()


def _finished(state, config):
    return state['epoch'] == config['epochs'] or (config['patience'] and state['stale'] >= config['patience'])


def _train_steps(root, spec, datasets, model, optimizer, state, remote, stop_at_step, evaluation):
    config = spec['config']
    batch_size = config['batch_size']
    inputs, targets = load_split(datasets, 'train', config['outcome_weight'])
    validation = load_split(evaluation, 'validation', config['outcome_weight'])
    while not _finished(state, config):
        generator = torch.Generator().manual_seed(config['seed'] + state['epoch'])
        order = torch.randperm(len(targets), generator=generator)
        while state['offset'] < len(order):
            indices = order[state['offset']:state['offset'] + batch_size]
            update_batch(model, optimizer, inputs[indices], targets[indices])
            state['offset'] += len(indices)
            state['step'] += 1
            end_epoch = state['offset'] == len(order)
            if end_epoch:
                validation_loss = _evaluate(model, validation, batch_size)
                previous = state['best_loss']
                if previous is None or validation_loss < previous:
                    state.update(best_loss=validation_loss, best_step=state['step'], stale=0)
                else:
                    state['stale'] += 1
                state['history'].append(dict(step=state['step'], loss=validation_loss))
                state['epoch'] += 1
                state['offset'] = 0
            paused = state['step'] == stop_at_step
            interval = config['checkpoint_batches']
            if end_epoch or paused or (interval and state['step'] % interval == 0):
                state.update(model=model.state_dict(), optimizer=optimizer.state_dict(), rng=torch.get_rng_state())
                lifecycle.save_checkpoint(root, spec, state, remote)
            if paused or end_epoch:
                break
        if paused:
            break
    return len(targets), len(validation[1])


def train(root, raw_config, remote=None, *, resume=False, stop_at_step=None):
    config = configuration(raw_config)
    datasets = dataset_lineage(root / 'datasets', config)
    evaluation = datasets
    if config['validation_dataset'] is not None:
        evaluation = dataset_lineage(root / 'datasets', config | {'dataset':config['validation_dataset']})
        if (config['dataset'] not in {d.id for d in evaluation}
                and config['validation_dataset'] not in {d.id for d in datasets}):
            raise ValueError('shared validation and training must be on the same dataset lineage')
    spec = training_spec(config, datasets)
    training_id = digest(encode(spec))
    if config['parent_generation'] is not None:
        parent = lifecycle.read_generation(root, config['parent_generation'], remote)
        model_id = None if parent['model'] is None else parent['model']['sha256']
        if model_id != config['parent_model']:
            raise ValueError('parent model differs from its generation record')
        source = datasets[-1].manifest
        if source.get('parent_generation') is None and (parent['status'] != 'baseline'
                or parent['engine_revision'] != source['engine_revision']):
            raise ValueError('classical dataset requires its producing baseline')
    latest = lifecycle.latest_checkpoint(root, training_id, remote)
    if latest is not None and not resume:
        raise ValueError('training already has a checkpoint; resume it explicitly')
    if stop_at_step is not None and (type(stop_at_step) is not int or stop_at_step <= (latest or 0)):
        raise ValueError('stop step must be greater than the current step')
    torch.set_num_threads(config['threads'])
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(config['seed'])
    model = make_network(config['width'], config['topology'])
    if latest is None and config['initialize_from'] is not None:
        initial = config['initialize_from']
        previous, checkpoint = lifecycle.read_checkpoint(root, initial['training_id'], initial['step'], remote)
        same = ('width', 'topology', 'parent_generation', 'parent_model')
        if any(previous['config'].get(k, DEFAULTS.get(k)) != config[k] for k in same):
            raise ValueError('initial checkpoint topology or producing generation differs')
        model.load_state_dict(checkpoint['model'])
    optimizer = torch.optim.Adam(model.parameters(), lr=config['learning_rate'], foreach=False)
    state = dict(step=0, epoch=0, offset=0, stale=0, history=[], best_step=None, best_loss=None)
    if latest is not None:
        saved_spec, state = lifecycle.read_checkpoint(root, training_id, latest, remote)
        if saved_spec != spec:
            raise ValueError('checkpoint training configuration differs')
        model.load_state_dict(state['model'])
        optimizer.load_state_dict(state['optimizer'])
        torch.set_rng_state(state['rng'])
    train_rows, validation_rows = _train_steps(root, spec, datasets, model, optimizer, state, remote, stop_at_step, evaluation)
    result = dict(training_id=training_id, step=state['step'], validation_history=state['history'],
                  train_rows=train_rows, validation_rows=validation_rows)
    if not _finished(state, config):
        return dict(result, status='paused')

    # Selection is recorded in the terminal checkpoint before opening the test split.
    selected_step = state['best_step']
    _, selected = lifecycle.read_checkpoint(root, training_id, selected_step, remote)
    model.load_state_dict(selected['model'])
    selection = dict(training_id=training_id, checkpoint_step=selected_step, final_step=state['step'],
                     validation_loss=state['best_loss'])
    if not config['defer_test']:
        test = load_split(datasets, 'test', config['outcome_weight'])
        selection.update(test_loss=_evaluate(model, test, config['batch_size']), test_rows=len(test[1]))
    if config['topology'] == 'residual8':
        return dict(result, status='complete', **selection)
    model_id, export_id = lifecycle.save_model(root, export(model), spec, selection, remote)
    return dict(result, status='complete', model_id=model_id, export_id=export_id, **selection)
