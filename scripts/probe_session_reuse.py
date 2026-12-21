#!/usr/bin/env python3
"""Probe: does a reused runtimeSessionId (or a new session on the same runtime) land on the same
machine, and does it see the previous trial's files?

    .venv/bin/python scripts/probe_session_reuse.py --config config.instances-priv10m.json --task fix-git

Steps (one runtime, the task's :instances image):
  1. session A: write /root/reuse-marker, print boot_id
  2. session A again (not stopped): marker still there?
  3. stop A, call A again: marker? boot_id?
  4. new session B: marker? boot_id?
boot_id (/proc/sys/kernel/random/boot_id) is the host kernel's, so equal ids mean the same machine.
"""
import argparse
import json
import time
import uuid

import boto3

import os, sys  # noqa: E401
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "runner"))
import bench  # noqa: E402

PROBE = "cat /proc/sys/kernel/random/boot_id; ls /root/reuse-marker 2>&1 | tail -1; cat /root/reuse-marker 2>/dev/null; true"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--task", default="fix-git")
    a = ap.parse_args()
    cfg = json.load(open(a.config))
    image = cfg["image_template"].format(task=a.task)
    sb = bench.Sandbox(cfg, "instances", image)
    sb.ensure()
    data = boto3.client("bedrock-agentcore", region_name=cfg["region"], config=bench.LONG)
    A = "probe-" + uuid.uuid4().hex + uuid.uuid4().hex[:8]
    B = "probe-" + uuid.uuid4().hex + uuid.uuid4().hex[:8]
    out = {}
    out["1_A_write"] = bench.run_command(data, sb.arn, A, f"echo trial-1 > /root/reuse-marker; {PROBE}", timeout=120)[1]
    out["2_A_again"] = bench.run_command(data, sb.arn, A, PROBE, timeout=120)[1]
    data.stop_runtime_session(agentRuntimeArn=sb.arn, runtimeSessionId=A, qualifier="DEFAULT")
    time.sleep(10)
    out["3_A_after_stop"] = bench.run_command(data, sb.arn, A, PROBE, timeout=120)[1]
    data.stop_runtime_session(agentRuntimeArn=sb.arn, runtimeSessionId=A, qualifier="DEFAULT")
    time.sleep(10)
    out["4_B_new"] = bench.run_command(data, sb.arn, B, PROBE, timeout=120)[1]
    data.stop_runtime_session(agentRuntimeArn=sb.arn, runtimeSessionId=B, qualifier="DEFAULT")
    print(json.dumps({"runtime": sb.name, **out}, indent=1))


if __name__ == "__main__":
    main()
