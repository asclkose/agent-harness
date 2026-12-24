---
name: harness-init
description: Start a new autonomous harness run from a task spec — scaffolds the run directory, seeds spec.md, sets it active. Use when beginning a new task you want the harness to drive to completion. Follow with /harness-run.
---

# harness-init — start a run

0. **Workspace wiring.** Before anything else, read this workspace's loop files: `<harness>/bin/wf config` → `loop` gives the guard profile, build map, verification oracle, reviewer traps and runs directory (`$HARNESS_RUNS`). Those files override the generic examples in these skills.

1. **Get the spec.** If the user gave a spec file, use it. Otherwise write one to a temp
   file using `templates/spec.template.md` and confirm the goal, acceptance criteria, and
   the sandbox/staging target with what's already known — do not block on missing detail you
   can reasonably infer; mark unknowns explicitly in the spec as `UNVERIFIED`.

2. **Create the run:**
   ```
   harness init --title "<short title>" --spec <path-to-spec.md> [--max-iters 60] [--max-attempts 3]
   ```
   (Or `python3 "$HARNESS_HOME/bin/harness" init ...`.) This creates
   `$HARNESS_RUNS/<id>/` (default `$HARNESS_HOME/runs/`) with `spec.md`, `plan.md`, `result.md`, `review.md`,
   `evidence/`, `state.json`, `status.jsonl`, and sets it ACTIVE.

3. **Write acceptance criteria as falsifiable checks.** In `plan.md`, restate the spec's
   "done" as concrete, machine-checkable assertions — each will become a DQ-oracle check.
   "works well" is not a criterion; "the translator returns the event for every behavior type in
   the producer's schema" or "`SELECT count(*) ...` returns ≥ N" is. Pick checks from the
   workspace oracle (`loop.oracle`). See `harness-dq`.

4. Hand off: tell the user the run id and that `/harness-run` will now drive it. Do **not**
   start driving inside this skill — invoke `/harness-run` (so the loop + Stop-hook engine
   own the long-running part).
