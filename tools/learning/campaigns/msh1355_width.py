"""Equal-work Chu width fits on the pilot's exact row ordering and Adam schedule."""

import time

from tools.experiments import gcp
from tools.experiments.core import digest
from tools.learning import assets, fit, stack
from tools.learning.campaign import objects
from . import msh1352 as pilot, msh1355 as study
from .msh1355_audit import checked, local_shards

PART_BYTES = 64 * 1024 * 1024


def checkpoint(store, base, out, entry):
    # The 1024-wide Adam payload exceeds the store's 128 MiB object maximum.
    # Publish immutable chunks, then commit the exact ordered file manifest.
    files = {}
    for filename in ('latest.pt', entry['model']):
        path = out / filename
        parts = []
        with path.open('rb') as stream:
            while data := stream.read(PART_BYTES):
                identity = digest(data)
                key = 'checkpoint-parts/' + identity
                assets.put(store, key, data)
                parts.append(dict(key=key, sha256=identity, size=len(data)))
        files[filename] = parts
    return objects.save(store, f"{base}/update-{entry['updates']:09d}.json", files)


def restore(store, ref, out):
    for filename, parts in objects.fetch(store, ref).items():
        if filename != 'latest.pt' and not filename.endswith('.nnue'):
            raise ValueError('unknown checkpoint file')
        if '/' in filename or not parts:
            raise ValueError('invalid checkpoint path or empty parts')
        with (out / filename).open('wb') as stream:
            for part in parts:
                data = checked(store, part)
                if len(data) != part['size']:
                    raise ValueError('short checkpoint part')
                stream.write(data)


def width_fit(store, cfg, work, index):
    start = time.monotonic()
    width = (128, 256, 512, 1024)[index]
    source = gcp.GCSStore(study.PILOT)
    saved = objects.get(source, 'fits/full/fit.json')
    base = f'fits/width-{width}-s1352'
    published = base + '/fit.json'
    if store.exists(published):
        raw = store.get(published)
        report = objects.get(store, published)
        if report['spec']['config'] != dict(saved['report']['spec']['config'], width=width):
            raise ValueError('published width control has different settings')
        checked(store, report['model'])
        return dict(
            width=width,
            status='complete',
            fit=dict(key=published, sha256=digest(raw)),
            held_loss=report['selected']['validation_loss'],
        )
    config = dict(saved['requested_config'], width=width)
    for role in ('shards', 'validation_shards'):
        config[role] = local_shards(source, saved[role], work, role)
    out = work / 'fit'
    out.mkdir()
    existing = sorted(key for key in store.list(base + '/update-') if key.endswith('.json'))
    progress = {}
    if existing:
        key = existing[-1]
        restore(store, dict(key=key, sha256=digest(store.get(key))), out)

    def persist(directory, entry):
        elapsed = time.monotonic() - start
        # The next epoch has the same row count. Stop at a resumable state
        # if its observed duration plus export/cleanup no longer fits this job.
        ending = elapsed + entry['seconds'] * 1.5 + 300 > 21600
        if entry['epoch'] == 1 or entry['epoch'] % 5 == 0 or entry['updates'] == 15625 or ending:
            progress['checkpoint'] = checkpoint(store, base, directory, entry)
            progress['updates'] = entry['updates']
        if ending and entry['updates'] < 15625:
            raise RemainingWindow

    class RemainingWindow(Exception):
        pass

    preflight_key = base + '/preflight.json'
    if not store.exists(preflight_key):
        preflight = fit.fit(config, out, resume=bool(existing), checkpoint=persist, stop_epoch=1)
        first = preflight['selected']
        data = (out / first['model']).read_bytes()
        cases = stack.native_parity(data, work / 'models', stack.ENGINES / 'mshogi')
        objects.save(
            store,
            preflight_key,
            dict(
                entry=first,
                bytes=len(data),
                checkpoint_bytes=(out / 'latest.pt').stat().st_size,
                parity=cases,
                peak_kib=pilot.peak_kib(),
                elapsed=time.monotonic() - start,
                projected_training_hours=15625 * first['seconds'] / first['updates'] / 3600,
            ),
        )
    try:
        report = fit.fit(config, out, resume=True, checkpoint=persist)
    except RemainingWindow:
        return dict(
            width=width,
            status='needs_another_six_hour_block',
            **progress,
            elapsed=time.monotonic() - start,
            preflight=objects.get(store, preflight_key),
        )
    entry = report['selected']
    if (entry['updates'], entry['examples_seen']) != (15625, 16000000):
        raise ValueError('width arm lost matched exposure')
    expected = saved['report']['spec']
    spec = report['spec']
    if spec['config'] != dict(expected['config'], width=width) or any(
        spec[field] != expected[field]
        for field in ('shards', 'validation_shards', 'train', 'validation', 'source_sha256')
    ):
        raise ValueError('width arm does not match the archived 64 control')
    data = (out / entry['model']).read_bytes()
    identity = digest(data)
    cases = stack.native_parity(data, work / 'models', stack.ENGINES / 'mshogi')
    key = f'models/{identity}.nnue'
    assets.put(store, key, data)
    report.update(
        model=dict(key=key, sha256=identity),
        width=width,
        native_parity=cases,
        model_bytes=len(data),
        peak_kib=pilot.peak_kib(),
        elapsed=time.monotonic() - start,
        checkpoint=progress.get('checkpoint')
        or dict(key=existing[-1], sha256=digest(store.get(existing[-1]))),
    )
    ref = objects.save(store, base + '/fit.json', report)
    return dict(width=width, status='complete', fit=ref, held_loss=entry['validation_loss'])
