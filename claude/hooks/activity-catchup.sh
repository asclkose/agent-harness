#!/usr/bin/env bash
# SessionStart hook: inject a compact catch-up so the agent starts already oriented.
#
# Why this is a hook and not an instruction: "run activity catchup before starting work" in
# AGENTS.md is a request the model can skip. This repo's own rule is that anything which must
# be true is mechanism, not instruction — so the catch-up is injected whether or not anyone
# remembers. That rule was being violated by the system that states it.
#
# Contract: prints context to stdout for Claude Code to inject, ALWAYS exits 0, and stays
# silent when there is nothing to say. It never emits a decision, so it cannot collide with a
# Stop/PreToolUse gate. Any failure inside is swallowed — a hook bug must never be able to
# brick a session.
set -uo pipefail

exit_quietly() { exit 0; }
trap exit_quietly ERR

SELF="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}" 2>/dev/null || true)"
[[ -n "$SELF" ]] || exit 0
HARNESS="$(cd "$(dirname "$SELF")/../.." && pwd)"
ACT="$HARNESS/bin/activity"
root="${ACTIVITY_ROOT:-$(git rev-parse --show-toplevel 2>/dev/null || true)}"
# The vault itself is not a repository. Its startup context is the harness.
[[ -z "$root" && "$(pwd -P)" == "$(dirname "$HARNESS")" ]] && root="$HARNESS"
[[ -n "$root" ]] && export ACTIVITY_ROOT="$root"
[[ -n "$ACT" && -x "$ACT" ]] || exit 0

# GLOBAL learnings and stated preferences apply in EVERY project, so they are injected even
# where there is no project log. Otherwise a lesson cascaded up to the global store would only
# ever be read back in the one repo that happened to have an activity/ directory — which
# defeats the entire point of cascading it.
GDIR="${ACTIVITY_GLOBAL:-$HARNESS/activity/global}"
have_local=0
[[ -n "$root" && -f "$root/activity/log.jsonl" ]] && have_local=1
if (( ! have_local )); then
  shopt -s nullglob
  learning_files=("$GDIR"/learnings/G-*.md)
  glearn="${#learning_files[@]}"
  gprefs=0
  [[ -f "$GDIR/PREFERENCES.md" ]] && gprefs="$(grep -c "^- \*\*" "$GDIR/PREFERENCES.md" 2>/dev/null || true)"
  if [[ "$glearn" == "0" && "$gprefs" == "0" ]]; then exit 0; fi
  echo "<!-- injected by activity-catchup.sh (SessionStart) -->"
  echo "## Carried over from other projects"
  echo ""
  echo "No activity log in this repo, but these apply everywhere:"
  echo ""
  for f in "$GDIR"/learnings/G-*.md; do
    [[ -e "$f" ]] || continue
    t="$(grep -m1 "^title:" "$f" 2>/dev/null | sed "s/^title: //")"
    d="$(grep -m1 "^durability:" "$f" 2>/dev/null | sed "s/^durability: //")"
    a="$(awk "/^## How to apply it/{f=1;next} f&&NF{print;exit}" "$f" 2>/dev/null)"
    echo "- **${t}** [${d}]"
    [[ -n "$a" ]] && echo "  ${a}"
  done
  if [[ "$gprefs" != "0" ]]; then
    echo ""
    echo "Stated preferences:"
    grep "^- \*\*" "$GDIR/PREFERENCES.md" | sed "s/\*\*//g" | sed "s/^- /- /"
  fi
  echo ""
  echo "Start a log here with: \`activity log --kind change --scope <p> --summary S --why W --how H\`"
  exit 0
fi

DAYS="${ACTIVITY_CATCHUP_DAYS:-14}"

# Capture first, then test. These CLIs carry findings in their exit codes, so a pipeline or a
# `|| fallback` here would misread a normal result as a failure.
summary="$("$ACT" catchup --days "$DAYS" 2>/dev/null || true)"
[[ -n "$summary" ]] || exit 0
stats="$("$ACT" stats 2>/dev/null || true)"

# Keep the injection small — this is charged on every session start, and the whole point of
# the resident-cost model is that standing context is a tax. Full detail is one command away.
echo "<!-- injected by activity-catchup.sh (SessionStart) -->"
echo "## Project memory — excerpt from the last ${DAYS} days"
echo
printf '%s\n' "$summary" | head -60
echo
if [[ -n "$stats" ]]; then
  printf '%s\n' "$stats" | grep -E 'entries over|learnings:|fidelity:' || true
fi
echo
echo "Full detail: \`activity catchup --all --full\` · one area: \`activity catchup --scope <dir>\`"
echo "Been here before? \`activity search <term>\`. What did I do? \`activity report --days 7\`."
echo "**Log every change** with a real \`why\`: \`activity log --kind change --scope <p> --summary S --why W --how H\`"
exit 0
