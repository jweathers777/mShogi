"""Submit a notified development job, or reconnect the owning terminal-event listener."""

import argparse
from pathlib import Path
from tools.experiments.core import decode, encode
from tools.experiments.gcp import GCSStore
from tools.learning.iteration import batch
from . import campaign


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--cloud", type=Path)
    args = parser.parse_args()
    store = GCSStore(campaign.STORE)
    if args.settings is None:
        result = batch.wait(store, args.job)
    else:
        if not args.cloud:
            parser.error("--cloud is required on submission")
        result = batch.submit(
            store,
            args.job,
            decode(args.settings.read_bytes()),
            decode(args.cloud.read_bytes()),
            program=campaign,
            worker="tools.learning.leaf.worker",
        )
    print(encode(result).decode(), end="", flush=True)
    if result["state"] != "SUCCEEDED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
