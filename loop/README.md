# Agentic Dev Harness

An autonomous, human-gated dev loop that runs **inside Claude Code** and drives one task to
completion over the course of hours — classify → trace → draft → sandbox deploy+test →
review / DQ / science gates → **human gate** → ship. It keeps "full context over hours" by
putting all durable state **on disk**, so the run survives context compaction and resumes
across sessions.

Stack-agnostic: the loop, gates, and safety rails are generic; you point it at your
environment with a **guard profile**, a **build map**, and your **verification oracle**.
Start with `docs/PORTING.md`.

## Why it works over hours
- **State lives on disk** (`runs/<id>/`: `spec.md`, `plan.md`, `status.jsonl`, `result.md`,
  `review.md`, `evidence/`, `state.json`). The conversation is scratch; the files are memory.
- A **Stop hook** force-continues an active run until the human gate or a terminal state —
  that's the engine that spans many model turns. A **no-progress guard** stops a spin.
- A deterministic **`harness` CLI** owns the state machine (skills carry judgment, the CLI
  carries state). Resume any time with `/harness-run`; rebuild state from the log if needed.

## Install (point Claude Code at this dir)
1. Run Claude Code from this directory (so `.claude/settings.json` + skills + agents load),
   **or** copy `.claude/` into your project and set `HARNESS_HOME` to this dir.
2. Export `HARNESS_HOME` and put the CLI on PATH:
   ```
   export HARNESS_HOME=/path/to/agent-loop
   export PATH="$HARNESS_HOME/bin:$PATH"     # enables `harness` and `pre-ship`
   ```
   The hooks self-resolve `HARNESS_HOME` from their own location, so they find `runs/` even
   if `$CLAUDE_PROJECT_DIR` differs.
3. **Install a guard profile** so "prod" and "sandbox" mean the right thing here:
   `cp profiles/aws.example.json "$HARNESS_HOME/profile.json"` and edit
   (see `profiles/README.md`). Then probe it — prod write blocked, staging write allowed,
   prod read allowed. Without a profile, every cloud write is treated as prod (fail-safe).
4. (Optional) wire `bin/pre-ship` as a pre-push hook or CI step, so nothing ships until gates
   are green and a human approved.
5. Write `build-map.md` (your build/deploy/test commands) and replace the checks in
   `.claude/skills/harness-dq/SKILL.md` with your real oracle. See **`docs/PORTING.md`**.

## Use
```
/harness-init      # scaffold a run from a spec (writes runs/<id>/, sets ACTIVE)
/harness-run       # drive the loop; runs autonomously to the human gate
# ... it stops at await_human and writes an approval summary to result.md ...
harness approve    # a HUMAN runs this after reviewing
/harness-run       # resumes: runs the ship step, finishes
```
Inspect any time: `harness state`, `harness status`, `harness gates`, `harness list`.

### Running it truly unattended (optional)
The Stop hook already spans turns within a session. To survive session end, wake it on an
interval with the built-in `/loop`:
```
/loop 15m /harness-run
```
Each wake re-reads state from disk and continues. It still **stops at the human gate** — by
design, nothing ships without you.

## The gates (each returns a typed verdict + evidence)
1. **review** — read-only `harness-reviewer` subagent, GO/NO-GO, re-derives from evidence.
2. **dq** — the verification oracle: falsifiable SQL assertions (`harness-dq`). This is
   the real correctness signal; see the archetype check set in that skill.
3. **science** — accuracy/parity vs a baseline (no-op-able).
Then **await_human** (approve), then **ship**. A `FAIL:fixable` bounces to `draft` (capped);
`FAIL:escalate` stops for a human.

## Safety
Propose-first, human-gated, grounded, prod-read-only — enforced by `hooks/guard_writes.py`
(prod/destructive/pre-approval-ship blocks), the Stop hook (budget + no-spin), and `pre-ship`.
See `context/safety-invariants.md`. `HARNESS_ALLOW_PROD=1` is the deliberate one-command
human override.

## Layout
```
bin/harness            state machine CLI          bin/pre-ship        ship-time gate
hooks/stop_gate.py     loop engine + no-spin       hooks/guard_writes.py   prod/ship guard
hooks/inject_grounding.sh   grounding reminder     lib/lint_slop.py  anti-slop linter
.claude/skills/*       the loop's judgment layer   .claude/agents/*  reviewer/dq/investigator
context/*              always-on steering          templates/*       spec/result/review
runs/<id>/             per-run durable state       docs/             ARCHITECTURE + PORTING
profiles/*.json        guard profiles (per stack)
```

## Verified
`bin/harness` and the hooks were exercised end-to-end (state transitions, fixable-bounce +
cap, human gate, `gates` exit code, Stop-hook continue/allow, guard block/allow, pre-ship,
linter) on Python 3.7.16 via `tests/test_harness.py`. See `docs/ARCHITECTURE.md`.
