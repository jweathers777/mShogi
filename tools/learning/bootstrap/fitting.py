"""Fit and compare topology and coverage on common family-disjoint validation data."""

import collections
import gzip
import math
import statistics
import subprocess
import time

import torch

from tools.experiments.core import decode, encode
from tools.learning import assets, generate, lifecycle, network, trainer
from . import generation
from .audit import arm_comparison, cluster, probability

BASE_FITS = [
    ('prefix64', 4096, 64, 'linear'),
    ('full64', 16384, 64, 'linear'),
    ('full128', 16384, 128, 'linear'),
    ('nonlinear64', 16384, 64, 'residual8'),
]


def write_predictions(store, key, rows):
    data = gzip.compress(b''.join(encode(r) for r in rows), mtime=0)
    assets.put(store, key, data)


def predictions(store, key):
    return [decode(line) for line in gzip.decompress(store.get(key)).splitlines()]


def read_assets(store, end, work):
    info = decode(store.get(f'dataset-{end}.json'))
    root = work / 'datasets'
    assets.fetch(root, info['id'], assets.cloud(network.GAME, network.PROFILE))
    return list(assets.ancestry(root, [info['id']]))


def sample_id(data, row):
    return f"{data.id}/{row['game_id']}/{row['ply']}"


@torch.no_grad()
def assess(model, lineage, part='validation'):
    inputs, _ = trainer.load_split(lineage, part, 0.25)
    quantized = network.quantized_predictor(model)
    raw = torch.cat([model(x) for x in inputs.split(256)]).tolist()
    integer = torch.cat([quantized(x) for x in inputs.split(256)]).tolist()
    clipped = {}
    for x in inputs.split(256):
        lanes = model.lanes(x)
        for label, mask in [('zero', lanes == 0), ('one', lanes == 1)]:
            clipped[label] = clipped.get(label, 0) + int(mask.sum())
    clipped = {key: n / (len(inputs) * model.width * 2) for key, n in clipped.items()}
    result = []
    cursor = 0
    for data in lineage:
        for row in data.rows(part):
            soft = probability(row['teacher_cp'])
            y = 0.75 * soft + 0.25 * row['result_to_move']
            p = probability(integer[cursor])
            own_king = next(i - 320 for i in row['inputs'][0] if 320 <= i < 384)
            king = (
                'advanced' if own_king // 8 > 1 else 'central' if 2 <= own_king % 8 <= 5 else 'wing'
            )
            r = dict(
                king=king,
                teacher_depth=row['teacher_depth'],
                id=sample_id(data, row),
                family=row['family'],
                cp=integer[cursor],
                p=p,
                target=y,
                teacher_p=soft,
                outcome=row['result_to_move'],
                loss=(p - y) ** 2,
                float_loss=(probability(raw[cursor]) - y) ** 2,
                pieces=len(row['inputs'][0]),
                source=row['game_id'].split('-')[0],
            )
            result.append(r)
            cursor += 1
    if cursor != len(integer):
        raise ValueError('assessment row count changed')
    return result, clipped


def summarize(rows):
    by_phase = collections.defaultdict(list)
    by_source = collections.defaultdict(list)
    by_king = collections.defaultdict(list)
    by_depth = collections.defaultdict(list)
    by_calibration = collections.defaultdict(list)
    for r in rows:
        phase = 'late' if r['pieces'] <= 12 else 'middle' if r['pieces'] <= 24 else 'early'
        by_phase[phase].append(r['loss'])
        by_source[r['source']].append(r['loss'])
        by_king[r['king']].append(r['loss'])
        by_depth[r['teacher_depth']].append(r['loss'])
        by_calibration[min(9, int(r['p'] * 10))].append(r['outcome'])
    return dict(
        king_mse={p: [len(v), statistics.mean(v)] for p, v in by_king.items()},
        depth_mse={str(p): [len(v), statistics.mean(v)] for p, v in by_depth.items()},
        rows=len(rows),
        mse=statistics.mean(r['loss'] for r in rows),
        float_mse=statistics.mean(r['float_loss'] for r in rows),
        teacher_mse=statistics.mean((r['p'] - r['teacher_p']) ** 2 for r in rows),
        outcome_brier=statistics.mean((r['p'] - r['outcome']) ** 2 for r in rows),
        mean_cp=statistics.mean(r['cp'] for r in rows),
        min_cp=min(r['cp'] for r in rows),
        max_cp=max(r['cp'] for r in rows),
        phase_mse={p: statistics.mean(v) for p, v in by_phase.items()},
        source_mse={p: statistics.mean(v) for p, v in by_source.items()},
        calibration={str(p): [len(v), statistics.mean(v)] for p, v in by_calibration.items()},
    )


def extension_fit(store, series):
    development = decode(store.get(f'development/{series}.json'))
    action = development['research_decision']['action']
    if development['enters_qualification'] or action not in (
        'stronger-trajectories',
        'more-coverage',
    ):
        raise ValueError('development decision does not authorize an extension of the corpus')
    parent_name = development['selected']
    fit = decode(store.get(f'fits/{parent_name}.json'))
    base = decode(store.get('dataset-16384.json'))
    child = decode(store.get('dataset-32768.json'))
    if (
        fit['settings']['dataset'] != base['id']
        or fit['settings']['validation_dataset'] != base['id']
        or (child['first'], child['end'], child['parents']) != (16384, 32768, [base['id']])
    ):
        raise ValueError(
            'extension must continue the development winner on its cumulative child corpus'
        )
    checkpoint = dict(training_id=fit['run']['training_id'], step=fit['run']['checkpoint_step'])
    return (
        parent_name + '-extension',
        32768,
        fit['settings']['width'],
        fit['settings']['topology'],
    ), checkpoint


def verify_extension_policy(manifest, desired, teacher):
    jobs = [p['settings'] for p in manifest['settings']['producer_manifests']]
    if not jobs or any(
        j['operation'] != 'generate'
        or j.get('force_strong', False) != (desired == 'stronger-trajectories')
        or j.get('teacher_nodes') != teacher
        for j in jobs
    ):
        raise ValueError(
            'extension producer settings differ from the selected play or teacher investment'
        )


def fit(store, cfg, work, index, evidence):
    if any(field in cfg for field in ('contender', 'initialize_from', 'validation_end')):
        raise ValueError(
            'campaign fits derive corpus, topology, and checkpoint from the research decision'
        )
    initial = None
    if 'extension_series' in cfg:
        (label, end, width, topology), initial = extension_fit(store, cfg['extension_series'])
    else:
        label, end, width, topology = BASE_FITS[index]
    eval_end = 16384
    evaluation = read_assets(store, eval_end, work)
    fit_id = decode(store.get(f'dataset-{end}.json'))['id']
    assets.fetch(work / 'datasets', fit_id, assets.cloud(network.GAME, network.PROFILE))
    parent = decode(store.get('baseline.json'))['id']
    settings = dict(
        dataset=fit_id,
        validation_dataset=evaluation[-1].id,
        seed=555,
        width=width,
        batch_size=1024,
        epochs=20,
        threads=2,
        learning_rate=0.001,
        patience=3,
        outcome_weight=0.25,
        parent_generation=parent,
        defer_test=True,
        topology=topology,
    )
    if label == 'full64':
        prefix_rows = evaluation[0].manifest['counts']['train']
        settings['checkpoint_batches'] = math.ceil(prefix_rows / settings['batch_size'])
    if initial is not None:
        child = assets.Dataset(work / 'datasets', fit_id).manifest
        if child['parents'] != [evaluation[-1].id] or (
            child['settings']['first'],
            child['settings']['end'],
        ) != (16384, 32768):
            raise ValueError('published child manifest does not extend the fixed assessment corpus')
        decision = decode(store.get(f"development/{cfg['extension_series']}.json"))
        teacher = decode(store.get('audit/decision.json'))['selected_teacher']
        verify_extension_policy(child, decision['research_decision']['action'], teacher)
        settings['initialize_from'] = initial
    remote = lifecycle.store()
    t = time.monotonic()
    run = trainer.train(work, settings, remote, resume=True)
    spec, state = lifecycle.read_checkpoint(
        work, run['training_id'], run['checkpoint_step'], remote
    )
    model = network.make_network(width, topology)
    model.load_state_dict(state['model'])
    q, valid_clip = assess(model, evaluation)
    write_predictions(evidence, f'fits/{label}/validation.jsonl.gz', q)
    training = trainer.dataset_lineage(work / 'datasets', trainer.configuration(settings))
    # Score the entire training split to measure the generalization gap.
    tr, train_clip = assess(model, training, 'train')
    metrics = dict(
        validation=summarize(q) | dict(clipped=valid_clip),
        training=summarize(tr) | dict(clipped=train_clip),
    )
    result = dict(
        name=label,
        settings=settings,
        run=run,
        metrics=metrics,
        train_seconds_to_assessment=time.monotonic() - t,
    )
    # Timings belong in run evidence. The durable decision must be idempotent.
    assets.put(
        store,
        f'fits/{label}.json',
        encode({k: v for k, v in result.items() if not k.startswith('train_seconds')}),
    )
    return result


def compare_rows(left, right):
    if len(left) != len(right) or any(x['id'] != y['id'] for x, y in zip(left, right, strict=True)):
        raise ValueError('comparison requires identical held-out inputs and ordering')
    return cluster((a['family'], a['loss'] - b['loss']) for a, b in zip(left, right, strict=True))


def audit_predictions(store, work):
    # Reuse the exact original pre-move observations. No validation or test game
    # entered the 256-game teacher audit, and unfinished games supply no labels.
    raw = {}
    for start in range(0, 320, generation.CHUNK):
        for row in generation.load_chunk(store, start):
            for item in row['game']['samples']:
                raw[(row['opening_id'], item['ply'])] = item
    assessed = []
    for i in range(8):
        for line in gzip.decompress(store.get(f'audit/part-{i}.jsonl.gz')).splitlines():
            row = decode(line)
            sample = raw.get((row['id'], row['ply']))
            tiers = [row['searches'][k] for k in ('cheap', 'medium', 'deep')]
            if sample and all(
                t['score'] is not None and t['depth'] > 0 and not t['mate'] for t in tiers
            ):
                assessed.append(
                    (row, sample, probability(tiers[1]['score']), probability(tiers[2]['score']))
                )
    inputs = torch.tensor(
        [
            [v + [network.FEATURES] * (network.MAX_PIECES - len(v)) for v in sample['inputs']]
            for _, sample, _, _ in assessed
        ],
        dtype=torch.int16,
    )
    result = {}
    for name, _, width, topology in BASE_FITS[1:]:
        run = decode(store.get(f'fits/{name}.json'))['run']
        _, state = lifecycle.read_checkpoint(
            work, run['training_id'], run['checkpoint_step'], lifecycle.store()
        )
        model = network.make_network(width, topology)
        model.load_state_dict(state['model'])
        quant = network.quantized_predictor(model)
        scores = torch.cat([quant(x) for x in inputs.split(256)]).tolist()
        pairs = [
            (row['family'], (probability(cp) - medium) ** 2, (medium - deep) ** 2)
            for (row, _, medium, deep), cp in zip(assessed, scores, strict=True)
        ]
        result[name] = dict(
            learner_teacher=cluster((f, l) for f, l, t in pairs),
            teacher_deep=cluster((f, t) for f, l, t in pairs),
            teacher_minus_learner=cluster((f, t - l) for f, l, t in pairs),
        )
    result['deep_outcome_by_source'] = {
        source: arm_comparison(
            (r['family'], r['strong'], (d - r['result']) ** 2)
            for r, _, _, d in assessed
            if r['source'] == source
        )
        for source in ('book', 'legal')
    }
    result['deep_outcome_by_play_arm'] = arm_comparison(
        (r['family'], r['strong'], (d - r['result']) ** 2) for r, _, _, d in assessed
    )
    return result


def corpus_summary(datasets):
    arms = collections.defaultdict(collections.Counter)
    phase_families = collections.defaultdict(set)
    sources = collections.Counter()
    arm_sources = collections.defaultdict(collections.Counter)
    arm_families = collections.defaultdict(set)
    calibration = []
    arm_by_game = {}
    for d in datasets:
        for game in d.rows('games'):
            arm = 'strong' if game['settings']['play_nodes'] == 16384 else 'weak'
            arm_by_game[game['opening_id']] = arm
            if generate.partition(game['family']) != 'train':
                continue
            source = game['opening_id'].split('-')[0]
            sources[source] += 1
            arm_sources[arm][source] += 1
            arm_families[arm].add(game['family'])
            g = arms[arm]
            g['games'] += 1
            g['plies'] += len(game['moves'])
            g['fallbacks'] += len(game['fallback_plies'])
            g['outcome_' + str(game['first_score_twice'])] += 1
            g['play_nodes'] += sum(v[1] for v in game['play_work'])
            g['teacher_nodes'] += sum(v[2] for v in game['teacher_work'])
        for row in d.rows('train'):
            arm = arm_by_game[row['game_id']]
            n = len(row['inputs'][0])
            phase = 'late' if n <= 12 else 'middle' if n <= 24 else 'early'
            arms[arm]['retained'] += 1
            calibration.append(
                (
                    row['family'],
                    arm == 'strong',
                    (probability(row['teacher_cp']) - row['result_to_move']) ** 2,
                )
            )
            phase_families[arm, phase].add(row['family'])
    return dict(
        training_arms={k: dict(v) for k, v in arms.items()},
        training_arm_sources={a: dict(v) for a, v in arm_sources.items()},
        training_arm_families={a: len(v) for a, v in arm_families.items()},
        shared_training_families=len(arm_families['strong'] & arm_families['weak']),
        retained_teacher_outcome_by_play_arm=arm_comparison(calibration),
        training_sources=dict(sources),
        phase_families={
            arm: {p: len(phase_families[arm, p]) for p in ('late', 'middle', 'early')}
            for arm in arms
        },
    )


def diagnostics(store, cfg, work, evidence):
    data = read_assets(store, 16384, work)
    requests = []
    for d in data:
        games = {r['opening_id']: r for r in d.rows('games')}
        openings = {r['id']: r for r in d.rows('openings')}
        for row in d.rows('validation'):
            game = games[row['game_id']]
            opening = openings[row['game_id']]
            requests.append(
                encode(dict(moves=opening['moves'] + game['moves'][: row['ply']], searches={}))
            )
    cp = subprocess.run(
        ['/opt/engines/chess_teacher'], input=b''.join(requests), capture_output=True, check=True
    )
    frozen = [decode(line)['static_cp'] for line in cp.stdout.splitlines()]
    names = [f[0] for f in BASE_FITS]
    rows = {name: predictions(evidence, f'fits/{name}/validation.jsonl.gz') for name in names}
    classical = [
        dict(
            r,
            cp=v,
            p=probability(v),
            loss=(probability(v) - r['target']) ** 2,
            float_loss=(probability(v) - r['target']) ** 2,
        )
        for r, v in zip(rows['full64'], frozen, strict=True)
    ]
    family_mse = {
        name: cluster((r['family'], r['loss']) for r in table) for name, table in rows.items()
    }
    best_linear = min(('full64', 'full128'), key=lambda name: family_mse[name]['mean'])
    gain = compare_rows(rows[best_linear], rows['nonlinear64'])
    prefix = decode(store.get('fits/prefix64.json'))['run']
    full = decode(store.get('fits/full64.json'))['run']
    step = min(
        prefix['checkpoint_step'],
        max(ep['step'] for ep in prefix['validation_history'] if ep['step'] <= full['step']),
    )
    _, state = lifecycle.read_checkpoint(work, full['training_id'], step, lifecycle.store())
    model = network.make_network(64, 'linear')
    model.load_state_dict(state['model'])
    prefix_comparable = rows['prefix64']
    if step != prefix['checkpoint_step']:
        _, prior = lifecycle.read_checkpoint(work, prefix['training_id'], step, lifecycle.store())
        narrow = network.make_network(64, 'linear')
        narrow.load_state_dict(prior['model'])
        prefix_comparable, _ = assess(narrow, data)
    common_full, _ = assess(model, data)
    equal_updates = compare_rows(prefix_comparable, common_full)
    result = dict(
        classical=summarize(classical),
        family_mse=family_mse,
        classical_minus_best=compare_rows(classical, rows[best_linear]),
        prefix_minus_full=compare_rows(rows['prefix64'], rows['full64']),
        best_linear=best_linear,
        comparable_updates=dict(prefix_step=step, full_step=step, difference=equal_updates),
        best_linear_minus_nonlinear=gain,
        nonlinear_admitted=gain['mean'] >= gain['se'],
    )
    result['audit_errors'] = audit_predictions(store, work)
    result['corpus'] = corpus_summary(data)
    assets.put(store, 'fits/decision.json', encode(result))
    return result
