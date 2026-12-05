"""Run one approved development operation from its immutable Batch settings."""

import argparse
import os
from pathlib import Path
import tempfile
from tools.experiments.core import encode
from tools.experiments.gcp import GCSStore
from tools.learning.train import worker_settings
from . import common


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    cfg = worker_settings(args.manifest, args.sha256)
    if (
        cfg["store"] != common.STORE
        or cfg["approval"] != common.APPROVAL
        or cfg["evidence"] != common.EVIDENCE
    ):
        raise ValueError("development campaign identity differs")
    index = int(os.environ.get("BATCH_TASK_INDEX", "0"))
    if not 0 <= index < cfg["tasks"]:
        raise ValueError("invalid task index")
    store = GCSStore(cfg["store"])
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if cfg["operation"] == "reserve" and cfg["tasks"] == 1:
            from .openings import reserve

            result = reserve(store, cfg, work)
        else:
            raise ValueError("unknown development operation")
    print(encode(result).decode(), flush=True)


if __name__ == "__main__":
    main()
