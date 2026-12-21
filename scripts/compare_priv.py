#!/usr/bin/env python3
"""Classify a privileged Instances batch and compare it task by task with round 2 (STANDARD).

    .venv/bin/python scripts/compare_priv.py runs/<batch>/results.jsonl [more results.jsonl ...]

Later files override earlier ones for the same task (fix-up runs). Prints a markdown table.
Categories: 通过 / 模型拒答 (Sonnet safeguards) / agent 超时 / 疑似权限问题 / agent 解题失败,
or the batch status for trials that did not finish.
"""
import json
import re
import sys

import boto3

R2 = "docs/results/round2-instances.md"
PERM = re.compile(r"Operation not permitted|cannot change ownership|EPERM|CAP_[A-Z_]+|"
                  r"Cannot set uid|setgroups|unshare: |chroot: cannot", re.I)


def round2():
    out = {}
    for line in open(R2):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0] and not cells[0].startswith(("任务", "---")):
            out[cells[0]] = (cells[2], cells[3])
    return out


def s3_text(s3, uri, name):
    bucket, key = uri[5:].split("/", 1)
    try:
        return s3.get_object(Bucket=bucket, Key=key.rstrip("/") + "/" + name)["Body"].read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        return ""


def classify(s3, row):
    if row["status"] != "done":
        return row["status"], (row.get("error") or "")[:100]
    s = row["summary"]
    if (s.get("reward") or 0) >= 1:
        return "通过", ""
    agent = s3_text(s3, row["results"], "agent.log")
    ver = s3_text(s3, row["results"], "verifier.log")
    if "safeguards flagged" in agent:
        return "模型拒答", "Sonnet 5.5 safeguards [cyber]"
    if "timed out" in (s.get("error") or ""):
        return "agent 超时", s["error"]
    m = PERM.search(ver) or PERM.search(agent[-20000:])
    if m:
        return "疑似权限问题", m.group(0)
    return "agent 解题失败", (s.get("error") or "")[:100]


def main():
    rows = {}
    for path in sys.argv[1:]:
        for line in open(path):
            r = json.loads(line)
            rows[r["task"]] = r
    s3 = boto3.client("s3", region_name="us-east-2")
    r2 = round2()
    print("| 任务 | 第二轮 STANDARD | 第三轮 PRIVILEGED | 说明 | agent s | restore s |")
    print("|---|---|---|---|---|---|")
    counts = {}
    for task in sorted(rows):
        cat, note = classify(s3, rows[task])
        counts[cat] = counts.get(cat, 0) + 1
        t = (rows[task].get("summary") or {}).get("timings_s") or {}
        prev = r2.get(task, ("-", "-"))[1]
        print(f"| {task} | {prev} | {cat} | {note.replace('|', '/')} | {t.get('agent', '-')} | {t.get('restore') or '-'} |")
    print()
    print("计数:", ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1])))


if __name__ == "__main__":
    main()
