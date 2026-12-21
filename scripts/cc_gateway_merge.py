#!/usr/bin/env python3
"""Replace rerun tasks in a run's results.jsonl with their rerun rows; keep the original.

    .venv/bin/python scripts/cc_gateway_merge.py runs/<log>.jsonl \\
        runs/<run-a>=runs/<run-a>-r1 runs/<run-b>=runs/<run-b>-r1,runs/<run-b>-r2

The original results.jsonl is copied once to results.pre-rerun.jsonl and every merge starts from
that copy, so running it again gives the same result. The newest rerun row for a task wins, except
that a rerun which never finished (lost etc.) does not hide an earlier finished one. Each replaced
trial is written to the log file given first (one JSON line per task).
"""
import json
import os
import shutil
import sys

log = open(sys.argv[1], "w")
for spec in sys.argv[2:]:
    main, reruns = spec.split("=", 1)
    backup = f"{main}/results.pre-rerun.jsonl"
    if not os.path.exists(backup):
        shutil.copy(f"{main}/results.jsonl", backup)
    rows = [json.loads(line) for line in open(backup) if line.strip()]
    new = {}
    for d in reruns.split(","):
        for line in open(f"{d}/results.jsonl"):
            if line.strip():
                r = json.loads(line)
                r["rerun_dir"] = d
                old = new.get(r["task"])
                if old and old.get("status") == "done" and r.get("status") != "done":
                    continue
                new[r["task"]] = r
    out = []
    for r in rows:
        n = new.get(r["task"])
        if n and not (r.get("status") == "done" and n.get("status") != "done"):
            log.write(json.dumps({"run": main, "task": r["task"], "model": r.get("model"),
                                  "original_run_id": r.get("run_id"), "original_status": r.get("status"),
                                  "original_reward": (r.get("summary") or {}).get("reward"),
                                  "original_error": (r.get("summary") or {}).get("error") or r.get("error"),
                                  "rerun_dir": n["rerun_dir"], "rerun_run_id": n.get("run_id"),
                                  "rerun_status": n.get("status"), "rerun_reward": (n.get("summary") or {}).get("reward")},
                                 ensure_ascii=False) + "\n")
            r = dict(n, retry_of=r.get("run_id"))
        out.append(r)
    with open(f"{main}/results.jsonl", "w") as f:
        f.writelines(json.dumps(r) + "\n" for r in out)
    print(main, "replaced", sum(1 for r in out if r.get("retry_of")), "of", len(out))
log.close()
