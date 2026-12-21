#!/usr/bin/env bash
# Run every Terminal-Bench 2.0 task on AgentCore Runtime Instances in PRIVILEGED mode.
#
#   scripts/run_priv_instances.sh <out-name> [jobs]
#
# Uses config.instances-priv.json (us-east-1 capacity provider, privilege_mode=PRIVILEGED),
# images <registry>/bench/{task}:instances, Claude Code + Sonnet 5.5 (same as round 2).
# Env overrides: HARNESS, MODEL, EFFORT (passed as --effort), IMAGE (template with {task}),
# TASKS (space-separated task names; default all). Harness pins such as BENCH_KIRO_VERSION pass through.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:?out-name}
JOBS=${2:-10}
CONFIG=${BENCH_CONFIG:-config.instances-priv.json}
PY=${PYTHON:-.venv/bin/python}
IMAGE=${IMAGE:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["image_template"])' "$CONFIG")}
ONLY=" ${TASKS:-} "
TASKS=()
for d in vendor/terminal-bench-2/*/; do
  n=$(basename "$d")
  [ "$ONLY" != "  " ] && [[ "$ONLY" != *" $n "* ]] && continue
  [ -f "$d/task.toml" ] && TASKS+=("${d%/}")
done
EFFORT_ARGS=(); [ -n "${EFFORT:-}" ] && EFFORT_ARGS=(--effort "$EFFORT")
[ -e "runs/$OUT" ] && { echo "runs/$OUT exists" >&2; exit 1; }
mkdir -p "runs/$OUT"
nohup "$PY" runner/batch.py --config "$CONFIG" --mode instances --image "$IMAGE" \
  --harness "${HARNESS:-claude-code}" --model "${MODEL:-global.anthropic.claude-sonnet-5-5}" \
  "${EFFORT_ARGS[@]}" --jobs "$JOBS" --out "runs/$OUT" "${TASKS[@]}" > "runs/$OUT/batch.log" 2>&1 < /dev/null &
echo "started runs/$OUT pid=$! (${#TASKS[@]} tasks, $JOBS at a time)"
