"""Digest-bound entry point for the competing-line study."""

import argparse
import os
from pathlib import Path
import tempfile

from tools.experiments.core import encode
from tools.experiments.gcp import GCSStore
from tools.learning.train import worker_settings
from . import pv_data as d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    cfg = worker_settings(args.manifest, args.sha256)
    store = GCSStore(cfg["store"])
    op = cfg["operation"]
    index = int(os.environ.get("BATCH_TASK_INDEX", "0"))
    if not 0 <= index < cfg["tasks"]:
        raise ValueError("unexpected worker index")
    with tempfile.TemporaryDirectory() as temp:
        if op == "pv-prepare" and cfg["tasks"] == 1:
            result = d.prepare(store, cfg)
        elif op in ("pv-label", "pv-merge", "pv-repeat", "pv-reliability"):
            from . import pv_labels

            result = pv_labels.run(store, cfg, Path(temp), index)
        elif op == "pv-fit":
            from . import pv_fit

            result = pv_fit.run(store, cfg, Path(temp), index)
        elif op in ("pv-select", "pv-openings"):
            from . import pv_selection

            result = pv_selection.run(store, cfg, Path(temp), index)
        else:
            raise ValueError("unexpected competing-lines operation")
    print(encode(result).decode(), flush=True)


if __name__ == "__main__":
    main()
