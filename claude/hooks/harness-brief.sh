#!/usr/bin/env bash
# SessionStart hook: inject bin/brief so every new agent knows the harness immediately.
#
# Why a hook: "read the harness" in AGENTS.md is a request the model can skip or do expensively
# (15+ tool calls). Anything that must be true is mechanism. Contract: prints to stdout, ALWAYS
# exits 0, emits no decision (cannot collide with a Stop/PreToolUse gate), silent on any failure.
set -uo pipefail
trap 'exit 0' ERR
SELF="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}" 2>/dev/null || true)"
[[ -n "$SELF" ]] || exit 0
B="$(cd "$(dirname "$SELF")/../.." && pwd)/bin/brief"
[[ -x "$B" ]] || exit 0
out="$("$B" 2>/dev/null || true)"
[[ -n "$out" ]] || exit 0
echo "<!-- injected by harness-brief.sh (SessionStart) -->"
printf '%s\n' "$out"
exit 0
