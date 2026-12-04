"""Make one pinned bootstrap Batch specification from a retained campaign manifest."""

import argparse
from pathlib import Path

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import batch_config


def specification(settings, uri, cloud, tasks):
    job = decode(settings)
    op = job['operation']
    if op.startswith('pv-'):
        expected = job['tasks'] if op in ('pv-label', 'pv-repeat') else 2 if op == 'pv-fit' else 1
    elif op in ('generate', 'audit', 'match', 'cv-match'):
        expected = job['tasks']
    elif op == 'fit':
        expected = 1 if 'extension_series' in job else 4
    elif op == 'performance':
        expected = len(job['candidates'])
    elif op in (
        'continue-fit',
        'fresh-openings',
        'shortlist',
        'cv-lock',
        'cv-screen',
        'catalog',
        'extend-catalog',
        'calibrate',
        'merge',
        'compare-serial',
        'audit-decision',
        'fit-diagnostics',
        'density-decision',
        'child-performance',
        'fixed-work-result',
        'development',
        'selection',
        'formal-finish',
    ):
        expected = 1
    else:
        raise ValueError(f'unknown bootstrap operation {op}')
    if type(expected) is not int or expected < 1 or tasks != expected:
        raise ValueError(f'{op} declares {expected} Batch tasks; got {tasks}')
    command = [
        '-m',
        'tools.learning.bootstrap.pv_worker' if op.startswith('pv-') else 'tools.learning.bootstrap.worker',
        '--manifest',
        uri,
        '--sha256',
        digest(settings),
    ]
    return batch_config(uri, job['image'], cloud, tasks, command)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', type=Path, required=True)
    parser.add_argument(
        '--manifest', required=True, help='Exact gs:// URI where these settings are stored'
    )
    parser.add_argument('--cloud', type=Path, required=True)
    parser.add_argument('--tasks', type=int, required=True)
    args = parser.parse_args()
    settings = args.settings.read_bytes()
    cloud = decode(args.cloud.read_bytes())
    print(encode(specification(settings, args.manifest, cloud, args.tasks)).decode(), end='')


if __name__ == '__main__':
    main()
