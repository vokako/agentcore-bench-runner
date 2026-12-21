#!/usr/bin/env bash
# Run Terminal-Bench 2.0 on AgentCore Runtime Instances (PRIVILEGED) in one batch per model:
#   - most tasks: $CONFIG (default config.instances-priv.json, c7i.xlarge 4 vCPU / 8 GiB, no limits)
#   - tasks with memory_mb > 6144 (8 GiB in task.toml, more than a c7i.xlarge has free): the m7i.xlarge
#     capacity provider (16 GiB) with the task's cpus / memory_mb enforced by a cgroup, as Harbor does
#   - the 4 images over the 2 GB image cap: :split (scripts/build_split.sh)
#
#   scripts/run_tb2_priv.sh <out-name> [jobs]
#
# Env: REGISTRY (ECR registry, required), CONFIG, HARNESS, MODEL, EFFORT, TASKS (space-separated names; default all 89). Harness pins such as
# BENCH_KIRO_VERSION pass through. Concurrency can be changed while running: echo N > runs/<out>/jobs
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:?out-name}
JOBS=${2:-3}
PY=${PYTHON:-.venv/bin/python}
CONFIG=${CONFIG:-config.instances-priv.json}
BIGMEM_CONFIG=${BIGMEM_CONFIG:-config.instances-priv-harbor-m7i.json}
REG=${REGISTRY:?set REGISTRY=<ACCOUNT_ID>.dkr.ecr.<REGION>.amazonaws.com}/bench
SPLIT="hf-model-inference mteb-leaderboard mteb-retrieve pytorch-model-recovery"
ONLY=" ${TASKS:-} "
DIRS=(); EXTRA=()
for d in vendor/terminal-bench-2/*/; do
  n=$(basename "$d")
  [ -f "$d/task.toml" ] || continue
  [ "$ONLY" != "  " ] && [[ "$ONLY" != *" $n "* ]] && continue
  DIRS+=("${d%/}")
  [[ " $SPLIT " == *" $n "* ]] && EXTRA+=(--task-image "$n=$REG/{task}:split")
  mem=$("$PY" -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb")).get("environment",{}).get("memory_mb") or 0)' "$d/task.toml")
  [ "$mem" -gt 6144 ] && EXTRA+=(--task-config "$n=$BIGMEM_CONFIG")
done
EFFORT_ARGS=(); [ -n "${EFFORT:-}" ] && EFFORT_ARGS=(--effort "$EFFORT")
[ -e "runs/$OUT" ] && { echo "runs/$OUT exists" >&2; exit 1; }
mkdir -p "runs/$OUT"
nohup "$PY" runner/batch.py --config "$CONFIG" --mode instances --image "$REG/{task}:instances" \
  --harness "${HARNESS:-claude-code}" --model "${MODEL:-global.anthropic.claude-sonnet-5-5}" \
  "${EFFORT_ARGS[@]}" --jobs "$JOBS" --out "runs/$OUT" "${EXTRA[@]}" "${DIRS[@]}" > "runs/$OUT/batch.log" 2>&1 < /dev/null &
echo "started runs/$OUT pid=$! (${#DIRS[@]} tasks, $JOBS at a time, overrides: ${#EXTRA[@]})"
