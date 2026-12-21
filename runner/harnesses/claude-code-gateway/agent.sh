# Runs Claude Code once, headless, against an Anthropic-compatible gateway instead of Bedrock.
# Same run as harnesses/claude-code (stream-json, bypassPermissions, prompt on stdin); only the
# model endpoint differs. Gateway: $BENCH_GATEWAY_URL (required, e.g. https://<GATEWAY_HOST>).
# Token: Claude Code's apiKeyHelper reads it at run time, with the execution role, from the Secrets
# Manager secret $BENCH_GATEWAY_SECRET (default bench/gateway-key) and sends it as
# "Authorization: Bearer" (what ANTHROPIC_AUTH_TOKEN would send). It is never in the environment,
# so the agent's own shell commands (env, printenv) cannot print it into the trajectory.
# Every model slot (main, opus/sonnet/haiku aliases, subagents, small/fast) is the model under test.
. /bench/env
export PATH=/opt/bench-node/bin:$PATH
unset CLAUDE_CODE_USE_BEDROCK ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
cat > /opt/bench/gateway-token.sh <<'H'
#!/bin/bash
. /bench/env
exec /opt/bench-node/bin/node /opt/bench/aws.mjs secret "${BENCH_GATEWAY_SECRET:-bench/gateway-key}"
H
chmod 700 /opt/bench/gateway-token.sh
mkdir -p /root/.claude
printf '%s\n' '{"apiKeyHelper": "/opt/bench/gateway-token.sh"}' > /root/.claude/settings.json
[ -n "${BENCH_GATEWAY_URL:-}" ] || { echo "BENCH_GATEWAY_URL is not set" >&2; exit 2; }
/opt/bench/gateway-token.sh > /dev/null || { echo "cannot read the gateway token secret" >&2; exit 2; }
export ANTHROPIC_BASE_URL="$BENCH_GATEWAY_URL"
export ANTHROPIC_MODEL="$BENCH_MODEL"
export ANTHROPIC_DEFAULT_OPUS_MODEL="$BENCH_MODEL" ANTHROPIC_DEFAULT_SONNET_MODEL="$BENCH_MODEL"
export ANTHROPIC_DEFAULT_HAIKU_MODEL="$BENCH_MODEL" ANTHROPIC_SMALL_FAST_MODEL="$BENCH_MODEL"
export CLAUDE_CODE_SUBAGENT_MODEL="$BENCH_MODEL"
export DISABLE_TELEMETRY=1 DISABLE_AUTOUPDATER=1 DISABLE_ERROR_REPORTING=1
# Claude Code refuses bypassPermissions as root unless it is told it is sandboxed.
export IS_SANDBOX=1
export TAR_OPTIONS=--no-same-owner

EFFORT_ARG=""; [ -n "$BENCH_EFFORT" ] && EFFORT_ARG="--effort $BENCH_EFFORT"
claude -p --permission-mode bypassPermissions --model "$BENCH_MODEL" $EFFORT_ARG \
  --output-format stream-json --verbose < /bench/instruction.md > /bench/agent.jsonl
exit $?
