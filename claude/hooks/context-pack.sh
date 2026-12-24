#!/usr/bin/env bash
# SessionStart hook: inject one part of bin/context-pack (harness + workflows + work context).
#
#   bash context-pack.sh <part> <parts>     SessionStart: one part of the pack
#   bash context-pack.sh changed            UserPromptSubmit: a short note naming pack sources edited
#                                           since this session's pack was built (each change once)
#
# Why parts: Claude Code caps each hook's output at 10,000 characters; a longer output becomes a
# 2 KB preview plus a file path that the model rarely opens. So settings.json registers <parts>
# copies of this hook, and each prints one chunk of at most 9,500 characters. Extra copies print
# nothing. Pi needs no parts: its extension injects the whole pack (agent-harness/pi/).
#
# Contract: ALWAYS exits 0 and emits no decision (cannot collide with a Stop/PreToolUse gate).
# Unlike harness-brief.sh it is NOT silent when broken: the user asked (2026-11-03) for full context
# every session, so part 1 says plainly that the pack is missing instead of starting blank.
set -uo pipefail
trap 'exit 0' ERR
part="${1:-1}"; parts="${2:-1}"
payload=""
[[ -t 0 ]] || payload="$(cat 2>/dev/null || true)"   # never block on a terminal (manual runs)
# session_id + source key one shared snapshot, so the parallel part hooks always split the same text
session="$(printf '%s' "$payload" | python3 -c 'import json,sys
try:
    d=json.load(sys.stdin); sid=d.get("session_id") or ""
    print(sid if sys.argv[1] == "changed" else ("%s-%s" % (sid, d.get("source") or "")) if sid else "")
except Exception:
    pass' "$part" 2>/dev/null || true)"
SELF="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "${BASH_SOURCE[0]}" 2>/dev/null || true)"
CP=""
[[ -n "$SELF" ]] && CP="$(cd "$(dirname "$SELF")/../.." && pwd)/bin/context-pack"
if [[ -z "$CP" || ! -x "$CP" ]]; then
  [[ "$part" == "1" ]] && echo "[context-pack hook: ${CP:-bin/context-pack} not found. Tell the user the harness context did not load; run agent-harness/bin/brief and read workcontext/Work/NOW.md and TODO.md by hand.]"
  exit 0
fi
T=(); command -v timeout >/dev/null 2>&1 && T=(timeout 25)
if [[ "$part" == "changed" ]]; then   # quiet unless something changed; never blocks the prompt
  [[ ${#T[@]} -gt 0 ]] && T=(timeout 8)
  [[ -n "$session" ]] && { ${T[@]+"${T[@]}"} "$CP" --changed "$session" --cwd "${CLAUDE_PROJECT_DIR:-$PWD}" 2>/dev/null || true; }
  exit 0
fi
args=(--part "$part" --parts "$parts" --cwd "${CLAUDE_PROJECT_DIR:-$PWD}")
[[ -n "$session" ]] && args+=(--session "$session")
# bounded below the 30 s hook timeout, so a hang is reported instead of killed silently
out="$(${T[@]+"${T[@]}"} "$CP" "${args[@]}" 2>/dev/null || true)"
if [[ -n "$out" ]]; then
  printf '%s\n' "$out"
elif [[ "$part" == "1" ]]; then   # part 1 is never legitimately empty
  echo "[context-pack hook: $CP printed nothing (crashed or timed out). Tell the user the harness context did not load; run agent-harness/bin/brief and read workcontext/Work/NOW.md and TODO.md by hand.]"
fi
exit 0
