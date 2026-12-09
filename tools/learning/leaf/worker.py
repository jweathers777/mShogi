"""Run one stage of John's approved F1 leaf study on an immutable manifest."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from tools.experiments.core import encode
from tools.experiments.gcp import GCSStore
from tools.learning.train import worker_settings
from tools.learning.iteration import common
from . import campaign


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    cfg = worker_settings(args.manifest, args.sha256)
    if (cfg["store"], cfg["evidence"], cfg["approval"]) != (
        campaign.STORE,
        campaign.EVIDENCE,
        campaign.APPROVAL,
    ):
        raise ValueError("unapproved leaf campaign")
    store = GCSStore(campaign.STORE)
    if (
        common.fetch(store, dict(key="campaign.json", sha256=campaign.APPROVAL))
        != campaign.APPROVED
    ):
        raise ValueError("campaign approval changed")
    index = int(os.environ.get("BATCH_TASK_INDEX", "0"))
    if not 0 <= index < cfg["tasks"]:
        raise ValueError("invalid task index")
    op = cfg["operation"]
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        if op in ("history", "pool", "reserve"):
            from . import openings

            result = getattr(openings, op)(store, cfg, work, index)
        elif op == "assemble":
            from . import data

            result = data.assemble(store, cfg, work, index)
        elif op in ("collect", "audit"):
            from . import supply

            result = getattr(supply, op)(store, cfg, work, index)
        elif op in ("fit", "lock", "panel", "select", "diagnose"):
            from . import study

            result = getattr(study, op)(store, cfg, work, index)
        elif op in ("clock", "clock-result"):
            from tools.learning.iteration import clock

            if cfg["stage"] not in ("first", "second", "classical", "attribution"):
                raise ValueError("this study only plays earned development blocks")
            cfg["series_prefix"] = "msh556leaf-"

            result = (
                clock.run(store, cfg, work, index)
                if op == "clock"
                else clock.summarize(store, cfg, work)
            )
        elif op in ("formal", "formal-result"):
            from . import formal

            result = (
                formal.run(store, cfg, work, index)
                if op == "formal"
                else formal.finish(store, cfg, work)
            )
        else:
            raise ValueError("unrecognized campaign stage")
    print(encode(result).decode(), end="", flush=True)


if __name__ == "__main__":
    main()
