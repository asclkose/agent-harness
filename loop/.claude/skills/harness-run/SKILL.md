---
name: harness-run
description: Drive the Agentic Dev Harness loop for the active run — classify → trace → draft → sandbox deploy+test → review/dq/science gates → human gate → ship. Resumes from disk; runs autonomously for hours; stops only at the human gate or a terminal state. Use to start/continue an autonomous task run.
---

# harness-run — the loop driver

You are driving a long-running, autonomous task to completion. **All durable state
lives on disk** under `$HARNESS_RUNS/<run_id>/` (default `$HARNESS_HOME/runs/`), so you can be interrupted,
compacted, or resumed at any time and lose nothing. The `harness` CLI is the single
source of truth for *where you are*; this skill is *what to do* at each step.

> If `harness` is not on your PATH, invoke it as `python3 "$HARNESS_HOME/bin/harness"`.

**Workspace wiring.** Before anything else, read this workspace's loop files: `<harness>/bin/wf config` → `loop` gives the guard profile, build map, verification oracle, reviewer traps and runs directory (`$HARNESS_RUNS`). Those files override the generic examples in these skills.

## Operating rules (MUST)
1. **Never skip the state machine.** Read `harness state` and `harness next` at the top
   of every iteration and do exactly what the current phase calls for.
2. **Ground every claim** (see `context/grounding-and-citation.md`): cite a primary
   source (code / docs / live infrastructure / database) or mark it UNVERIFIED. Observe the
   artifact; never trust a summary — including your own.
3. **prod is read-only.** All writes go to the sandbox/staging environment. The PreToolUse guard
   will block prod/destructive commands and any ship step before approval — do not fight it.
4. **Stop only** at `await_human` or a terminal state. The Stop hook will otherwise nudge
   you to continue; that is expected.
5. **On failure, run the self-heal protocol** (`context/self-heal-protocol.md`) before
   retrying. Record a `FAIL:fixable` (auto-retries, capped) or `FAIL:escalate` (stops).

## The loop
Repeat until the run is terminal or `awaiting_human`:

```
harness state          # where am I
harness next           # what to do
```

Then act on the current **phase**:

- **classify** — Read `spec.md`. Classify the task (bug / migration / feature /
  investigation) and its blast radius. Write findings + a short plan to `plan.md`.
  → `harness advance --to trace_locate`

- **trace_locate** — Find where the change lives and how the pipeline is wired. For wide
  reads, fan out **read-only** investigators via the `harness-investigate` skill and
  synthesize. Record grounded facts (with citations) in `plan.md`.
  → `harness advance --to draft`

- **draft** — Make the **smallest reversible change** that satisfies the spec. Write a
  diff summary and the evidence you intend to produce to `result.md` (use
  `templates/result.template.md`). Keep the change small and reviewable.
  → `harness advance --to sandbox_deploy`

- **sandbox_deploy** — Deploy to the **staging/sandbox** stage only, via the
  `harness-sandbox` skill (its environments come from the workspace build map; anything that
  pushes code off the machine needs the human's approval first). On success → `harness advance --to sandbox_test`.

- **sandbox_test** — Run the job/tests green in sandbox. Save raw output (run ids, logs,
  row counts) to `evidence/`. → `harness advance --to review`.

- **review** *(gate)* — Invoke the `harness-review` skill (dispatches the read-only
  `harness-reviewer` subagent on `result.md` + the diff; it writes `review.md`).
  → `harness record --gate review --verdict <PASS|FAIL:fixable|FAIL:escalate> --evidence review.md`

- **dq** *(gate)* — Invoke the `harness-dq` skill (the verification oracle: the
  deterministic assertions for this task; dispatches `harness-dq-verifier`). It writes
  `evidence/dq.json`.
  → `harness record --gate dq --verdict <...> --evidence evidence/dq.json`

- **science** *(gate)* — If the change affects model/data outputs, run accuracy/parity vs
  a baseline and record the verdict. If not applicable, record `PASS` with a one-line
  note explaining why it's a no-op. → `harness record --gate science --verdict <...>`

- **await_human** — **STOP.** Write a crisp approval summary to `result.md`: the spec,
  the diff, every gate's evidence, and residual risks. Present it to the user and end
  your turn. Do **not** run `harness approve` yourself — only a human does.

- **ship** — (Reached only after a human ran `harness approve`.) Run the ship step now. The
  `pre-ship` gate / guard will re-check gates+approval. Then `harness finish --status done`.

## Budget & termination
- Respect `max_iterations` (shown in `harness state`). If exhausted:
  `harness finish --status exhausted` and escalate with a cited summary.
- If a gate hits `FAIL:fixable` more than `max_attempts` times, the CLI escalates to the
  human gate automatically. Don't loop past it.

## Resuming
A fresh session resumes by running `harness claim` (so the guard and the Stop gate follow
this session, and the CLI accepts its commands) and then re-invoking `/harness-run`: it reads
state from disk. After a compaction in the same session no claim is needed. If `state.json` is ever lost, `harness rebuild` reconstructs it
from the append-only `status.jsonl`.
