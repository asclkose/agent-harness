# Architecture

> Stack-agnostic. To adapt it to a new environment see `PORTING.md` — you change a guard
> profile, a build map, and the verification oracle; not the state machine.

## Layers
- **State (deterministic):** `bin/harness` — a stdlib-only Python state machine. Owns the
  phase graph, gate verdicts, attempt/budget counters, and the append-only event log. This
  is the single source of truth; everything else reads it. State on disk is what makes the
  loop compaction-proof and resumable.
- **Judgment:** `.claude/skills/*` — what to do at each phase (the `harness-run` driver +
  per-phase skills). Skills narrate/decide; they call the CLI to move state.
- **Isolation:** `.claude/agents/*` — subagents for the heavy/gated work (`harness-reviewer`
  read-only GO/NO-GO, `harness-dq-verifier` runs the assertions, `harness-investigator`
  read-only fan-out). Keeps the main loop's context lean over a long run.
- **Rails (deterministic):** `hooks/*` + `bin/pre-ship` + `lib/lint_slop.py` — the Stop-hook
  loop engine, the PreToolUse prod/ship guard, the slop linter, the ship-time gate.
- **Steering (always-on):** `CLAUDE.md` + `context/*` — invariants re-injected every turn.

## Phase graph
```
classify → trace_locate → draft → sandbox_deploy → sandbox_test
        → [review] → [dq] → [science] → await_human → ship → done
```
`advance` steps non-gate phases (or bounces to `draft`); it refuses to skip a gate. `record`
moves through a gate: `PASS` advances, `FAIL:fixable` bounces to `draft` (attempt++, capped
→ escalate), `FAIL:escalate` → `await_human`. Reaching `await_human` sets `awaiting_human`;
only a human `approve` moves to `ship`; `finish` sets a terminal status.

## The loop engine (how "hours" happens)
`hooks/stop_gate.py` runs on Stop. If the ACTIVE run is `active`, under budget, and made
progress since the last check, it emits `{"decision":"block","reason": <next action>}` —
Claude Code then keeps going instead of ending the turn. It **allows** the stop at terminal
/ `awaiting_human` / budget-exhausted / stalled (no iteration progress across 3 checks).
`/loop 15m /harness-run` extends this across sessions; each wake resumes from disk.

## Safety model
`hooks/guard_writes.py` (PreToolUse:Bash) fails **closed** on prod/destructive patterns and
on ship (PR-create / push) before all-gates-green + human approval; fails **open** on parse errors so
a hook bug can't brick the session. `bin/pre-ship` re-checks lint + gates + approval at ship
time. Reviewer is read-only *by tool allowlist* (no Edit/Write/Bash), so it cannot fix-and-
pass.

## Verification performed (2026-08-29, Python 3.7.16)
- State machine: init → advance chain → gate FAIL:fixable bounce (attempt cap) → re-advance
  → gates PASS → `await_human` → `approve` → `finish done`; guards reject advancing at a
  gate and recording the wrong gate; `gates` exits 0 iff all green; `rebuild` reconstructs
  state from `status.jsonl`.
- Hooks: Stop hook emits `decision:block` on an active run and is silent on a terminal run;
  guard blocks a prod profile, `rm -rf /`, and `gh pr create` pre-approval, allows benign
  `ls` and post-approval `git push`; `pre-ship` passes when clean+green+approved; `lint_slop`
  flags 5 tells and `--fix` clears the mechanical ones (banned *phrases* are left for a
  human, by design).

## Known limits / tuning
- Prod detection in `guard_writes.py` is a conservative heuristic. Do not edit the code to
  adapt it — point it at a `profiles/*.json` (see `profiles/README.md`). With no profile it
  fails safe: every cloud write is blocked.
- **Prod detection must be verb-anchored.** Match on the *mutating verb* plus a prod target,
  never on the mere appearance of a prod name or context flag. A bare `--context prod` in the
  prod list also blocks prod *reads* — which silently disables the oracle's ability to inspect
  prod, the one thing it must be able to do. `kubectl get/logs` and `terraform plan` against
  prod must stay allowed; only `apply`/`delete`/mutating verbs are blocked. Regression tests
  cover both directions; keep them.
- The reviewer re-derives from evidence artifacts (no Bash); wire read-only query MCP tools
  into its allowlist if you want it to re-run SELECTs independently.
- `science` is a no-op-able gate for pure-data tasks; record PASS with a reason.
