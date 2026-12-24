#!/usr/bin/env python3
"""
Stop hook = the loop engine + a no-progress guard.

While the ACTIVE run is mid-flight (status=active), under its iteration budget,
and still making progress, this BLOCKS the Stop event — which tells Claude Code
to keep going instead of ending the turn. That is what lets one task run for
hours across many model turns while all durable state lives on disk.

It ALLOWS the stop (returns control to you) when the run is terminal, at the
human gate, over budget, or stalled (no progress across several checks).

Fail-open: any error allows the stop. A hook must never trap the session.
"""
from __future__ import annotations
import json
import os
import subprocess
import sys
from pathlib import Path

STALL_MAX = 3  # consecutive stop-checks with no iteration progress -> allow stop

def home() -> Path:
    return Path(os.environ.get("HARNESS_HOME") or Path(__file__).resolve().parent.parent)

def runs_dir() -> Path:
    return Path(os.environ["HARNESS_RUNS"]).expanduser() if os.environ.get("HARNESS_RUNS") else home() / "runs"

def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0
    try:
        H = home()
        ap = runs_dir() / "ACTIVE"
        if not ap.exists():
            return 0
        rid = ap.read_text().strip()
        if not rid:
            return 0
        sp = runs_dir() / rid / "state.json"
        if not sp.exists():
            return 0
        st = json.loads(sp.read_text())
        # HARNESS_STOP_SCOPE=owner (workspace-wide install): drive only the session that owns
        # the run. Other sessions stop normally and never touch the run's stall counter.
        if os.environ.get("HARNESS_STOP_SCOPE") == "owner":
            owner, sid = st.get("owner_session"), (payload or {}).get("session_id")
            if not owner or owner != sid:
                return 0
        status = st.get("status")
        iters = int(st.get("iterations", 0))
        maxit = int(st.get("max_iterations", 60))

        # Terminal or waiting on a human -> let the turn end.
        if status in ("done", "failed", "exhausted", "blocked", "awaiting_human"):
            if status == "awaiting_human":
                sys.stderr.write("[harness] run is awaiting human approval; stopping so you can review.\n")
            return 0

        # Budget spent -> stop and let the agent finish 'exhausted'.
        if iters >= maxit:
            sys.stderr.write(f"[harness] iteration budget {iters}/{maxit} reached; "
                             f"run `harness finish --status exhausted` and escalate.\n")
            return 0

        # No-progress guard: don't force-continue a spin.
        meta_p = runs_dir() / rid / ".stopmeta.json"
        try:
            meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
        except Exception:
            meta = {}
        last = int(meta.get("last_iter", -1))
        stalls = int(meta.get("stalls", 0))
        stalls = 0 if iters > last else stalls + 1
        try:
            meta_p.write_text(json.dumps({"last_iter": iters, "stalls": stalls}))
        except Exception:
            pass
        if stalls >= STALL_MAX:
            sys.stderr.write(f"[harness] no progress across {stalls} stop-checks; stopping to avoid a "
                             f"spin. Inspect `harness state` / `harness status` and nudge it.\n")
            return 0

        # Ask the state machine what to do next (single source of truth).
        try:
            nxt = subprocess.run(
                [sys.executable, str(H / "bin" / "harness"), "next", "--id", rid],
                capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception:
            nxt = "Run `harness next` for the next step."
        reason = (
            f"The harness run '{rid}' is NOT complete (status=active, phase={st.get('phase')}, "
            f"iter {iters}/{maxit}). Do not stop. Continue the loop now:\n{nxt}\n"
            "Advance/record via the `harness` CLI as you go. You may stop only at the human "
            "gate (await_human) or a terminal state.")
        print(json.dumps({"decision": "block", "reason": reason}))
        return 0
    except Exception as e:
        sys.stderr.write(f"[harness stop_gate] non-fatal: {e}\n")
        return 0

if __name__ == "__main__":
    sys.exit(main())
