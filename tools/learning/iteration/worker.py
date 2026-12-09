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
        if cfg["operation"] in ("reserve", "anchor-map") and cfg["tasks"] == 1:
            from .openings import reserve

            result = reserve(store, cfg, work)
        elif (
            cfg["operation"] in ("width-scalar", "width-pointwise")
            and cfg["tasks"] == 1
        ):
            from . import width

            result = (
                width.scalar if cfg["operation"] == "width-scalar" else width.pointwise
            )(store, cfg, work)
        elif cfg["operation"] in ("original", "audit") and cfg["tasks"] == 1:
            from . import supply

            result = (
                supply.prepare if cfg["operation"] == "original" else supply.audit
            )(store, cfg, work)
        elif cfg["operation"] == "collect":
            from . import supply

            result = supply.collect(store, cfg, work, index)
        elif cfg["operation"] == "width-native" and cfg["tasks"] == 1:
            from . import diagnostics

            result = diagnostics.width(store, cfg, work)
        elif cfg["operation"] == "successors" and cfg["tasks"] == 1:
            from . import corpus

            result = corpus.materialize_successors(store, cfg, work)
        elif cfg["operation"] == "assemble" and cfg["tasks"] == 1:
            from . import corpus

            result = corpus.assemble(store, cfg, work)
        elif cfg["operation"] in ("control-fit", "study-fit"):
            from . import fit

            result = fit.run(store, cfg, work, index)
        elif cfg["operation"] == "panel":
            from . import panel

            result = panel.collect(store, cfg, work, index)
        elif cfg["operation"] == "select" and cfg["tasks"] == 1:
            from . import panel

            result = panel.select(store, cfg, work)
        elif cfg["operation"] == "study-checks" and cfg["tasks"] == 1:
            from . import study_checks

            result = study_checks.run(store, cfg, work)
        elif cfg["operation"] == "clock":
            from . import clock

            result = clock.run(store, cfg, work, index)
        elif cfg["operation"] == "clock-result" and cfg["tasks"] == 1:
            from . import clock

            result = clock.summarize(store, cfg, work)
        else:
            raise ValueError("unknown development operation")
    print(encode(result).decode(), flush=True)


if __name__ == "__main__":
    main()
