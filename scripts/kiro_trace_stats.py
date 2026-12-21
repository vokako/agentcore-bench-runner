#!/usr/bin/env python3
"""Per-trial behaviour stats from kiro-cli 3.x stream-json traces (ACP events), for the runs
classified by kiro_priv_report.py.

    .venv/bin/python scripts/kiro_trace_stats.py --classes cls.json --out stats.json

--classes is the --json output of kiro_priv_report.py ({label: {task: {cat, dir, ...}}}). For each
trial it reads agent.jsonl from S3 and records:
  tools      tool calls of any kind            shell   tool calls of kind "execute"
  edits      tool calls of kind "edit"         failed  tool calls that ended "failed"
  steps      model responses: a run of assistant text / tool calls after the previous tool
             results came back counts as one (stream-json has no per-request event in 3.x)
  stop       runFinished stopReason            asks    final text asks the user to confirm or decide
  final      last 300 characters of the final text
"""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor

import boto3

s3 = boto3.client("s3", region_name="us-east-2")
ASK = re.compile(r"(\?\s*$|\bshould I\b|\bwould you like\b|\bdo you want\b|\blet me know\b|\bif you want\b|"
                 r"\btell me\b|\bconfirm\b|\bwant me to\b|\bshall I\b)", re.I | re.M)


def fetch(uri):
    bucket, key = uri[5:].split("/", 1)
    try:
        return s3.get_object(Bucket=bucket, Key=key.rstrip("/") + "/agent.jsonl")["Body"].read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def stats(text):
    s = dict(tools=0, shell=0, edits=0, failed=0, steps=0, stop=None, final="", asks=False)
    pending, in_response = set(), False
    for line in text.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        d = e.get("data") or {}
        if e.get("type") == "runFinished":
            s["stop"] = d.get("stopReason")
            s["final"] = (d.get("finalText") or "")[-300:]
            continue
        u = d.get("update") or {}
        kind = u.get("sessionUpdate")
        if kind in ("agent_message_chunk", "tool_call"):
            if not in_response:
                s["steps"] += 1
                in_response = True
            if kind == "tool_call":
                s["tools"] += 1
                s["shell"] += u.get("kind") == "execute"
                s["edits"] += u.get("kind") == "edit"
                pending.add(u.get("toolCallId"))
        elif kind == "tool_call_update" and u.get("status") in ("completed", "failed"):
            s["failed"] += u.get("status") == "failed"
            pending.discard(u.get("toolCallId"))
            if not pending:
                in_response = False
    tail = s["final"][-200:]
    s["asks"] = bool(ASK.search(tail))
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--classes", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    classes = json.load(open(a.classes))
    jobs = []
    for label, tasks in classes.items():
        for task, v in tasks.items():
            if v.get("results"):
                jobs.append((label, task, v["results"]))
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(lambda j: (j[0], j[1], stats(fetch(j[2]))), jobs))
    out = {}
    for label, task, st in res:
        out.setdefault(label, {})[task] = st
    json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"{len(res)} trials -> {a.out}")


if __name__ == "__main__":
    main()
