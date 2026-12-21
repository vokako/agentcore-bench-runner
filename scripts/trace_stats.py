"""Per-trial behaviour stats from agent traces (Codex `exec --json` and Claude Code stream-json).

    python scripts/trace_stats.py <trials-root> [--out stats.jsonl]

<trials-root>/<task>/<run_id>/ must hold agent.jsonl and summary.json (copied from the run's S3
prefix). Prints nothing per trial; writes one JSON line per trial with:
  tools        tool calls of any kind
  shell        shell commands run
  edits        file writes / patches
  failed       shell commands with a non-zero exit (Codex) or is_error results (Claude)
  tests        shell commands that look like running tests or the program under test
  installs     apt / pip / npm / cargo installs
  bg           Claude background tasks (Task / run_in_background)
  msgs         assistant text messages (narration)
  first_edit   index of the first edit among tool calls (how long it explores before writing)
  out_tok      output tokens incl. reasoning; reason_tok where the harness reports it
"""
import argparse
import glob
import json
import os
import re

TEST = re.compile(r"\b(pytest|unittest|Rscript|go test|cargo test|npm test|make test|ctest|test\.sh|"
                  r"python3? [^|;&]*test|\./[\w./-]+|node [\w./-]+\.js|gcc|g\+\+|make\b)")
INSTALL = re.compile(r"\b(apt(-get)? install|pip3? install|uv pip install|npm (i|install)\b|cargo install|conda install)")


def codex(lines):
    s = dict(tools=0, shell=0, edits=0, failed=0, tests=0, installs=0, bg=0, msgs=0, first_edit=None,
             out_tok=None, reason_tok=None, cmds=[])
    for e in lines:
        if e.get("type") == "turn.completed":
            u = e.get("usage") or {}
            s["out_tok"] = (s["out_tok"] or 0) + (u.get("output_tokens") or 0)
            s["reason_tok"] = (s["reason_tok"] or 0) + (u.get("reasoning_output_tokens") or 0)
        if e.get("type") != "item.completed":
            continue
        it = e["item"]
        t = it.get("type")
        if t == "agent_message":
            s["msgs"] += 1
        elif t == "command_execution":
            s["tools"] += 1; s["shell"] += 1
            cmd = it.get("command") or ""
            s["cmds"].append(cmd[:160])
            if it.get("exit_code") not in (0, None):
                s["failed"] += 1
            if TEST.search(cmd): s["tests"] += 1
            if INSTALL.search(cmd): s["installs"] += 1
            if re.search(r"cat\s*>|tee |apply_patch|sed -i|>\s*\S+\.(py|R|c|js|go|rs|sh|txt|json)", cmd) and s["first_edit"] is None:
                s["first_edit"] = s["tools"]
        elif t in ("file_change", "patch"):
            s["tools"] += 1; s["edits"] += 1
            if s["first_edit"] is None: s["first_edit"] = s["tools"]
        elif t in ("mcp_tool_call", "web_search", "todo_list"):
            s["tools"] += 1
    return s


def claude(lines):
    s = dict(tools=0, shell=0, edits=0, failed=0, tests=0, installs=0, bg=0, msgs=0, first_edit=None,
             out_tok=None, reason_tok=None, cmds=[])
    for e in lines:
        t = e.get("type")
        if t == "assistant":
            for b in e["message"].get("content") or []:
                if b.get("type") == "text":
                    s["msgs"] += 1
                if b.get("type") != "tool_use":
                    continue
                s["tools"] += 1
                name, inp = b.get("name"), b.get("input") or {}
                if name == "Bash":
                    s["shell"] += 1
                    cmd = inp.get("command") or ""
                    s["cmds"].append(cmd[:160])
                    if TEST.search(cmd): s["tests"] += 1
                    if INSTALL.search(cmd): s["installs"] += 1
                    if inp.get("run_in_background"): s["bg"] += 1
                elif name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
                    s["edits"] += 1
                    if s["first_edit"] is None: s["first_edit"] = s["tools"]
                elif name == "Task":
                    s["bg"] += 1
        elif t == "user":
            c = e["message"].get("content")
            for b in c if isinstance(c, list) else []:
                if b.get("type") == "tool_result" and b.get("is_error"):
                    s["failed"] += 1
        elif t == "result":
            u = e.get("usage") or {}
            s["out_tok"] = u.get("output_tokens")
            s["reason_tok"] = (u.get("output_tokens_details") or {}).get("thinking_tokens")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", default="trace_stats.jsonl")
    a = ap.parse_args()
    n = 0
    with open(a.out, "w") as out:
        for p in glob.glob(os.path.join(a.root, "*", "*", "agent.jsonl")):
            d = os.path.dirname(p)
            try:
                sm = json.load(open(os.path.join(d, "summary.json")))
                lines = [json.loads(l) for l in open(p) if l.strip().startswith("{")]
            except Exception:
                continue
            if not lines:
                continue
            fn = claude if any(x.get("type") in ("assistant", "system") for x in lines[:5]) else codex
            s = fn(lines)
            s.update(task=sm.get("task"), run_id=sm.get("run_id"), harness=sm.get("harness"), model=sm.get("model"),
                     effort=(sm.get("usage") or {}).get("effort"), reward=sm.get("reward"),
                     agent_s=(sm.get("timings_s") or {}).get("agent"), usage=sm.get("usage"))
            out.write(json.dumps(s) + "\n")
            n += 1
    print(f"{n} trials -> {a.out}")


if __name__ == "__main__":
    main()
