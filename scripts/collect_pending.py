#!/usr/bin/env python3
"""Finish collecting trials whose batch.py process died while they were still running.

    .venv/bin/python scripts/collect_pending.py --config config.instances-priv.json \\
        --out runs/<batch> <task>...

For each task, takes its newest run under <results_prefix>/runs/<task>/ in S3, rebuilds the
row from submitted.json, waits for summary.json the same way batch.py does, and appends
the row to <out>/results.jsonl.
"""
import argparse
import concurrent.futures as cf
import json
import os
import sys

import boto3

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runner"))
import batch  # noqa: E402
import bench  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--margin", type=int, default=1800)
    ap.add_argument("tasks", nargs="+")
    args = ap.parse_args()
    cfg = json.load(open(args.config))
    cfg.setdefault("results_region", cfg["region"])
    s3 = boto3.client("s3", region_name=cfg["results_region"])
    bucket, root = cfg["results_bucket"], cfg.get("results_prefix", "bench-runner")

    def one(task):
        got = s3.list_objects_v2(Bucket=bucket, Prefix=f"{root}/runs/{task}/", Delimiter="/")
        prefix = sorted(p["Prefix"] for p in got.get("CommonPrefixes", []))[-1]
        rec = batch.read_json(s3, bucket, f"{prefix}submitted.json")
        row = {"task": task, "mode": rec.get("mode"), "image": rec.get("image"), **rec,
               "results": f"s3://{bucket}/{prefix}", "status": "submitted"}
        t = bench.load_task(os.path.join("vendor/terminal-bench-2", task))
        row = batch.wait_one(cfg, row, t["agent_timeout"] + t["verifier_timeout"], args.margin)
        print(task, row["status"], (row.get("summary") or {}).get("reward"), flush=True)
        return row

    with cf.ThreadPoolExecutor(len(args.tasks)) as pool, \
            open(os.path.join(args.out, "results.jsonl"), "a") as out:
        for f in cf.as_completed([pool.submit(one, t) for t in args.tasks]):
            out.write(json.dumps(f.result()) + "\n")
            out.flush()


if __name__ == "__main__":
    main()
