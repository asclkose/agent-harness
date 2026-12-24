#!/usr/bin/env bash
# Notify me when a Claude agent finishes or needs input, and keep the notice
# pending until I actually come back to that agent.
#
# Usage (from settings.json hooks):  agent-notify.sh <kind>
#   done | subagent | task | attention   record + notify
#   ack                                  clear this session's pending notice
#
# State lives in ~/.claude/notifications/ (override with CLAUDE_NOTIF_DIR; the
# test suite sets it so a run never touches your real pending notices)
#   history.jsonl          every notification ever, append-only
#   pending/<session>.json unacknowledged notices, one per session
#
# A notice is created when an agent stops and is cleared when you next submit a
# prompt to that session (UserPromptSubmit) - i.e. it persists until you come
# back to the agent. Read them with `agent-notifs`.
#
# Popups are suppressed while the pane is focused; the pending entry is written
# regardless. Set CLAUDE_NOTIFY_ALWAYS=1 to always pop.
# Not managed by herdr; safe to edit.

set -uo pipefail

kind="${1:-done}"
payload="$(cat 2>/dev/null || true)"

KIND="$kind" PAYLOAD="$payload" python3 - <<'PY'
import json, os, shutil, subprocess, sys, time
from pathlib import Path

kind = os.environ.get("KIND", "done")
try:
    hook = json.loads(os.environ.get("PAYLOAD") or "{}")
except Exception:
    hook = {}

root = Path(os.environ.get("CLAUDE_NOTIF_DIR") or Path.home() / ".claude" / "notifications")
pending_dir = root / "pending"
history = root / "history.jsonl"
try:
    pending_dir.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

session = hook.get("session_id") or "unknown"


def safe_name(s):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in str(s))[:80]


pending_file = pending_dir / f"{safe_name(session)}.json"

# --- ack: you came back and typed at this agent, so the notice is resolved ---
if kind == "ack":
    try:
        pending_file.unlink()
    except Exception:
        pass
    sys.exit(0)


def run(argv, timeout=3):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.stdout if p.returncode == 0 else None
    except Exception:
        return None


def pane_state():
    """herdr's view of this pane, or None when not running under herdr."""
    if os.environ.get("HERDR_ENV") != "1" or not shutil.which("herdr"):
        return None
    out = run(["herdr", "pane", "current"])
    if not out:
        return None
    try:
        return json.loads(out).get("result", {}).get("pane", {})
    except Exception:
        return None


def last_assistant_text(transcript, limit=200):
    if not transcript:
        return None
    try:
        lines = Path(transcript).read_text(errors="replace").splitlines()
    except Exception:
        return None
    for line in reversed(lines[-400:]):
        try:
            entry = json.loads(line)
        except Exception:
            continue
        msg = entry.get("message") or {}
        if entry.get("type") != "assistant" and msg.get("role") != "assistant":
            continue
        content = msg.get("content")
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            text = " ".join(
                b.get("text", "") for b in content
                if isinstance(b, dict) and b.get("type") == "text"
            )
        else:
            continue
        text = " ".join(text.split())
        if text:
            return text[: limit - 1] + "…" if len(text) > limit else text
    return None


pane = pane_state() or {}
label = pane.get("terminal_title_stripped") or Path(hook.get("cwd") or os.getcwd()).name
cwd = hook.get("cwd") or os.getcwd()
agent = hook.get("agent_id") or hook.get("agent_name") or hook.get("subagent_type")

TITLES = {
    "done":      f"Claude finished — {label}",
    "subagent":  f"Subagent finished{f' ({agent})' if agent else ''} — {label}",
    "task":      f"Background task finished — {label}",
    "attention": f"Claude needs you — {label}",
}
title = TITLES.get(kind, TITLES["done"])
body = hook.get("message") if kind == "attention" else last_assistant_text(hook.get("transcript_path"))
body = body or cwd
sound = "request" if kind == "attention" else "done"

record = {
    "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
    "epoch": int(time.time()),
    "kind": kind,
    "title": title,
    "body": body,
    "label": label,
    "cwd": cwd,
    "session_id": session,
    "pane_id": pane.get("pane_id") or os.environ.get("HERDR_PANE_ID"),
    "workspace_id": os.environ.get("HERDR_WORKSPACE_ID"),
    "tab_id": os.environ.get("HERDR_TAB_ID"),
    "focused": pane.get("focused"),
    "transcript_path": hook.get("transcript_path"),
}

# --- pending notice: persists until this session's next UserPromptSubmit ---
try:
    pending_file.write_text(json.dumps(record, indent=2))
except Exception:
    pass

# --- popup delivery ---
suppressed = os.environ.get("CLAUDE_NOTIFY_ALWAYS") != "1" and pane.get("focused") is True
channels = []

if suppressed:
    channels.append("suppressed:pane-focused")
else:
    if pane and run(["herdr", "notification", "show", title, "--body", body, "--sound", sound]):
        channels.append("herdr")
    if os.environ.get("TMUX"):
        run(["tmux", "display-message", title])
        channels.append("tmux")
    if not channels:
        try:
            with open("/dev/tty", "w") as tty:
                tty.write("\a")
            channels.append("bell")
        except Exception:
            channels.append("none")

record["delivery"] = channels

# --- history: append-only, records what delivery actually did ---
try:
    with history.open("a") as fh:
        fh.write(json.dumps(record) + "\n")
except Exception:
    pass
PY

exit 0
