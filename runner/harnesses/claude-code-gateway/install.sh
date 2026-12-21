# Claude Code CLI (npm), pinned: $BENCH_CLAUDE_VERSION, default 2.1.334 (npm "latest" on 2026-12-02).
# Also installs the Secrets Manager SDK that aws.mjs needs to read the gateway token at run time.
# Runs after runner/install.sh, with /opt/bench-node on PATH.
quiet npm install -g --silent "@anthropic-ai/claude-code@${BENCH_CLAUDE_VERSION:-2.1.334}"
cd /opt/bench && quiet npm install --silent @aws-sdk/client-secrets-manager && cd /
echo "claude=$(claude --version 2>/dev/null | head -1)"
