#!/usr/bin/env python3
"""Classify kiro-cli privileged Instances runs (several models) and print the tables for the results doc.

    .venv/bin/python scripts/kiro_priv_report.py --json out.json \\
        <label>=runs/<a>,runs/<b>,... [<label>=...]

For each label the run directories are read in order; a later row for the same task replaces an
earlier one (split-image batches, reruns of infrastructure losses). Categories, checked in order:
not done (batch status) / 限流 (Kiro ClientThrottleError) / 模型容量限流 (ModelThrottleError) / 模型拒答 / agent 超时 / 端口 8080 冲突 /
agent 解题失败. Credits are kiro-cli's own metering; kiro-cli 3.x reports them once per turn, so a
trial killed at the agent timeout has none.
"""
import argparse
import json
import statistics
from concurrent.futures import ThreadPoolExecutor

import boto3

USD_PER_CREDIT = 0.02
REFUSAL = ("safeguards flagged", "The selected model cannot continue this conversation", "refused to respond")
THROTTLE = ("ClientThrottleError", "faster than your rate limit")            # account / API key rate limit
MODEL_BUSY = ("ModelThrottleError", "is experiencing high traffic")         # the model's own capacity
BAD_REQUEST = ("Improperly formed request",)                                # Kiro rejected the model request
PORT_TASKS = {"pypi-server", "nginx-request-logging"}
INFRA = {"限流", "模型容量限流", "lost", "runner-error", "submit-failed", "timeout", "no-image"}
s3 = boto3.client("s3", region_name="us-east-2")


def s3_text(uri, name):
    bucket, key = uri[5:].split("/", 1)
    try:
        return s3.get_object(Bucket=bucket, Key=key.rstrip("/") + "/" + name)["Body"].read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def classify(row):
    if row.get("status") != "done":
        return row.get("status") or "unknown"
    s = row["summary"]
    if (s.get("reward") or 0) >= 1:
        return "通过"
    jsonl = s3_text(row["results"], "agent.jsonl")
    errors = [ln for ln in jsonl.splitlines() if ln.startswith('{"type":"runError"')]
    if any(t in e for e in errors for t in THROTTLE):
        return "限流"
    if any(t in e for e in errors for t in MODEL_BUSY):
        return "模型容量限流"
    if any(t in e for e in errors for t in BAD_REQUEST):
        return "Kiro 请求错误"
    log = s3_text(row["results"], "agent.log")
    fin = [ln for ln in jsonl.splitlines() if ln.startswith('{"type":"runFinished"')]
    if any(p in log or (fin and p in fin[-1]) for p in REFUSAL):
        return "模型拒答"
    if "timed out" in (s.get("error") or ""):
        return "agent 超时"
    if row["task"] in PORT_TASKS and "8080" in log:
        return "端口 8080 冲突"
    return "agent 解题失败"


def load(dirs):
    rows = {}
    for d in dirs:
        for line in open(f"{d}/results.jsonl"):
            if line.strip():
                r = json.loads(line)
                r["_dir"] = d
                old = rows.get(r["task"])
                if old and old.get("status") == "done" and r.get("status") != "done":
                    continue  # a later launch failure does not hide an earlier graded trial
                rows[r["task"]] = r
    return rows


def later_lost(dirs):
    """Tasks whose newest row across dirs is a lost trial."""
    last = {}
    for d in dirs:
        for line in open(f"{d}/results.jsonl"):
            if line.strip():
                r = json.loads(line)
                r["_dir"] = d
                last[r["task"]] = r
    return {t: r for t, r in last.items() if r.get("status") == "lost"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--fast30", default="benchmarks/tb2-fast30.txt")
    ap.add_argument("--hard20", default="benchmarks/tb2-hard20.txt")
    ap.add_argument("specs", nargs="+")
    a = ap.parse_args()
    subset = lambda p: {t.strip() for t in open(p) if t.strip() and not t.startswith("#")}  # noqa: E731
    fast30, hard20 = subset(a.fast30), subset(a.hard20)
    out = {}
    for spec in a.specs:
        label, dirs = spec.split("=", 1)
        rows = load(dirs.split(","))
        with ThreadPoolExecutor(16) as ex:
            cats = dict(zip(rows, ex.map(classify, rows.values())))
        # A rerun of a throttled trial that was itself lost replaces the throttled row (newest outcome).
        for t, r in later_lost(dirs.split(",")).items():
            if cats.get(t) in INFRA and cats[t] != "lost":
                rows[t], cats[t] = r, "lost"
        tasks = {}
        for t, r in rows.items():
            s = r.get("summary") or {}
            u = s.get("usage") or {}
            tasks[t] = {"cat": cats[t], "dir": r["_dir"], "credits": u.get("credits"), "results": r.get("results"),
                        "reward": s.get("reward"),
                        "agent_s": (s.get("timings_s") or {}).get("agent"),
                        "version": r.get("harness_version"), "effort": u.get("effort") or r.get("effort")}
        out[label] = tasks
        counts = {}
        for v in tasks.values():
            counts[v["cat"]] = counts.get(v["cat"], 0) + 1
        cred = [v["credits"] for v in tasks.values() if v["credits"] is not None]
        times = [v["agent_s"] for v in tasks.values() if v["agent_s"] is not None]
        p = lambda S: sum(tasks.get(t, {}).get("cat") == "通过" for t in S)  # noqa: E731
        print(f"## {label}: tasks {len(tasks)}, pass {counts.get('通过', 0)}, "
              f"TB2-50 {p(fast30) + p(hard20)} (fast30 {p(fast30)}, hard20 {p(hard20)})")
        print("   counts:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))
        if cred:
            print(f"   credits total {sum(cred):.1f} over {len(cred)} trials, mean {statistics.mean(cred):.2f}, "
                  f"median {statistics.median(cred):.2f}, USD/task {statistics.mean(cred) * USD_PER_CREDIT:.3f}; "
                  f"no credits: {len(tasks) - len(cred)}")
        if times:
            print(f"   agent s median {statistics.median(times):.0f}, mean {statistics.mean(times):.0f}")
        infra = sorted(t for t, v in tasks.items() if v["cat"] in INFRA)
        print("   infra (rerun):", " ".join(infra) or "-")
        print("   versions:", sorted({str(v["version"]) for v in tasks.values()}),
              "effort:", sorted({str(v["effort"]) for v in tasks.values()}))
    if a.json:
        json.dump(out, open(a.json, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
