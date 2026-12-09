"""Submit an iteration Batch job and wait on its terminal Pub/Sub notification."""

import argparse
from pathlib import Path
import subprocess
import tempfile

from tools.experiments import gcp
from tools.experiments.core import decode, digest, encode
from tools.learning import assets
from . import common


def configuration(cloud):
    cloud = dict(cloud)
    cloud.setdefault(
        "notification_topic", f"projects/{cloud['project']}/topics/mshogi-batch-events"
    )
    return gcp.validate_config(cloud)


def wait(store, name):
    """The listener checks once on entry, then wakes on a matching terminal event."""
    key = f"jobs/{name}"
    cloud = decode(store.get(key + "/cloud.json"))
    try:
        result = gcp.wait_for_completion(name, cloud)
    except gcp.BatchJobFailed as failure:
        # Store the real UID-scoped terminal event even when a worker failed.
        result = failure.result
    job = result["job"]
    receipt = dict(
        name=job["name"],
        uid=job["uid"],
        state=job["status"]["state"],
        completion_source=result["completion_source"],
        notification=result["notification"],
        topic=cloud["notification_topic"],
    )
    target = key + "/completion.json"
    if store.exists(target):
        prior = decode(store.get(target))
        if (prior["uid"], prior["state"]) != (receipt["uid"], receipt["state"]):
            raise ValueError("stored completion belongs to a different job")
        return prior
    common.save(store, target, receipt)
    return receipt


def submit(
    store,
    name,
    settings,
    cloud,
    *,
    program=common,
    worker="tools.learning.iteration.worker",
):
    key = f"jobs/{name}"
    cfg = dict(
        settings,
        store=program.STORE,
        evidence=program.EVIDENCE,
        approval=program.APPROVAL,
    )
    cloud = configuration(dict(cloud, store_uri=program.EVIDENCE))
    raw = encode(cfg)
    uri = f"{program.STORE}/{key}/settings.json"
    cmd = ["-m", worker, "--manifest", uri, "--sha256", digest(raw)]
    spec = gcp.batch_config(uri, cfg["image"], cloud, cfg["tasks"], cmd)
    assets.put(store, key + "/settings.json", raw)
    common.save(store, key + "/cloud.json", cloud)
    common.save(store, key + "/batch.json", spec)
    with tempfile.TemporaryDirectory() as folder:
        batch = Path(folder) / "batch.json"
        batch.write_bytes(encode(spec))
        subprocess.run(
            [
                "gcloud",
                "batch",
                "jobs",
                "submit",
                name,
                "--project",
                cloud["project"],
                "--location",
                cloud["region"],
                "--config",
                str(batch),
            ],
            check=True,
        )
    return wait(store, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="action", required=True)
    launch = modes.add_parser(
        "submit", help="publish, submit and wait for one approved job"
    )
    launch.add_argument("--job", required=True)
    launch.add_argument("--settings", type=Path, required=True)
    launch.add_argument("--cloud", type=Path, required=True)
    monitor = modes.add_parser("wait", help="reconnect a listener to an existing job")
    monitor.add_argument("--job", required=True)
    args = parser.parse_args()
    store = gcp.GCSStore(common.STORE)
    if args.action == "submit":
        result = submit(
            store,
            args.job,
            decode(args.settings.read_bytes()),
            decode(args.cloud.read_bytes()),
        )
    else:
        result = wait(store, args.job)
    print(encode(result).decode(), end="", flush=True)
    if result["state"] != "SUCCEEDED":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
