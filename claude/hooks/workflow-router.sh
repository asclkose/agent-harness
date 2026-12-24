#!/usr/bin/env bash
# UserPromptSubmit hook: route the prompt to a workflow so nobody has to type `wf start`.
#
# A PR link + "review", a ticket + "fix", "start a project"... each gets a short instruction
# block naming the workflow, how to size it, and that the time estimate comes before any work.
# Prompts without a strong signal get nothing (bin/wf-route decides; see its docstring).
#
# DELIBERATELY PASSIVE: prints context, emits no decision, always exits 0. A router that can
# block prompts would be a single point of failure for every session.
set -uo pipefail
trap 'exit 0' ERR

SELF="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}" 2>/dev/null || true)"
[[ -n "$SELF" ]] || exit 0
ROUTE="$(cd "$(dirname "$SELF")/../.." && pwd)/bin/wf-route"
[[ -x "$ROUTE" ]] || exit 0

if [[ "${1:-}" == "--session-start" ]]; then
  "$ROUTE" --session-start 2>/dev/null || true
else
  "$ROUTE" 2>/dev/null || true
fi
exit 0
