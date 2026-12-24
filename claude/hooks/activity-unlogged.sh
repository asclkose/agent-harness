#!/usr/bin/env bash
# Stop hook: surface work that was done but never logged.
#
# The read side of the memory spine was mechanised first (activity-catchup.sh on SessionStart),
# which left an asymmetry: an agent was guaranteed to READ the log and only *asked* to write it.
# Writing matters more — an unwritten log makes the catch-up worthless. This closes that.
#
# It CANNOT author the entries. A machine recovers what changed from the diff; it cannot recover
# why, and the why is the entire value. So this reports the gap loudly and leaves the reasons to
# whoever has the context.
#
# DELIBERATELY PASSIVE. It prints and always exits 0, emitting no decision, because
# loop/hooks/stop_gate.py is the Stop-hook loop engine and two decision-emitting hooks on Stop
# make continue-vs-halt undefined. Reporting is enough; blocking here would break the engine.
set -uo pipefail
trap 'exit 0' ERR

root="$(git rev-parse --show-toplevel 2>/dev/null || true)"
[[ -n "$root" && -f "$root/activity/log.jsonl" ]] || exit 0

SELF="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}" 2>/dev/null || true)"
[[ -n "$SELF" ]] || exit 0
ACT="$(cd "$(dirname "$SELF")/../.." && pwd)/bin/activity"
export ACTIVITY_ROOT="$root"
[[ -n "$ACT" && -x "$ACT" ]] || exit 0

DAYS="${ACTIVITY_UNLOGGED_DAYS:-3}"

# Capture first, then test. `unlogged` exits 1 when there IS a gap — that is a finding, not a
# failure, so a pipeline or `|| fallback` here would misread it.
out="$("$ACT" unlogged --days "$DAYS" 2>/dev/null || true)"
[[ -n "$out" ]] || exit 0

# Nothing to say when the log is complete.
printf '%s' "$out" | grep -q 'every commit is logged' && exit 0

# Also flag uncommitted work, which cannot be logged by sha yet but is still unrecorded.
dirty="$(git -C "$root" status --porcelain 2>/dev/null | head -5 || true)"

echo ""
echo "── activity: unlogged work ─────────────────────────────────────"
printf '%s\n' "$out" | head -20
if [[ -n "$dirty" ]]; then
  echo ""
  echo "uncommitted changes not yet in the log:"
  printf '%s\n' "$dirty" | sed 's/^/  /'
fi
echo ""
echo "Log each change with a real why:"
echo "  activity log --kind change --scope <path> --summary S --why W --how H --ref <sha>"
echo "Or draft them from git, then fill the reasons:  activity backfill"
echo "────────────────────────────────────────────────────────────────"
exit 0
