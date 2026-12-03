"""Make one pinned bootstrap Batch specification from a retained campaign manifest."""

import argparse
from pathlib import Path

from tools.experiments.core import decode, digest, encode
from tools.experiments.gcp import batch_config


def specification(settings, uri, cloud, tasks):
    job = decode(settings)
    command = [
        '-m',
        'tools.learning.bootstrap.worker',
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
