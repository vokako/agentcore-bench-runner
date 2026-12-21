#!/usr/bin/env bash
# Start run_suite.sh jobs one by one, only while fewer than MAX_BATCHES batch.py processes run.
# Keeps total trials in flight <= MAX_BATCHES x jobs, to stay under Bedrock rate limits.
#   scripts/queue_runs.sh <queue-file>    lines: out-name harness model effort jobs task-list
set -uo pipefail
cd "$(dirname "$0")/.."
MAX_BATCHES=${MAX_BATCHES:-8}
while read -r out harness model effort jobs list; do
  [ -z "${out:-}" ] || [ "${out#\#}" != "$out" ] && continue
  [ -e "runs/$out" ] && { echo "skip $out"; continue; }
  while [ "$(pgrep -fc 'runner/batch.py')" -ge "$MAX_BATCHES" ]; do sleep 30; done
  echo "$(date -u +%T) start $out"
  scripts/run_suite.sh "$out" "$harness" "$model" "$effort" "$jobs" "$list"
  sleep 20
done < "$1"
echo "$(date -u +%T) queue done"
