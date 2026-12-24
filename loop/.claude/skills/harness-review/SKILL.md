---
name: harness-review
description: Run the read-only reviewer gate on the active run — dispatches the harness-reviewer subagent to independently re-derive each claimed result from evidence and return GO/NO-GO. Use at the review phase of a harness run.
---

# harness-review — the reviewer gate

The reviewer is a **separate, read-only subagent** so it cannot "fix and pass." Its job
is to try to break the change, not to confirm it.

1. Ensure `result.md` exists and references the diff and the execution evidence in
   `evidence/` (test output, probe output, run ids, query results). **If nothing was actually
   run, that alone is a NO-GO** — record `FAIL:fixable` and go back to draft.

2. Dispatch the **`harness-reviewer`** subagent (Agent tool, `subagent_type:
   harness-reviewer`). Pass it: the run dir path, `result.md`, `plan.md`, the diff, the
   `evidence/` listing, and the absolute paths of the workspace reviewer traps
   (`wf config` → `loop.reviewer_traps`) and review knowledge base (`knowledge`), which it
   reads as its checklist. It cannot run commands, so resolve the paths for it. It is **read-only and cannot write**, so it returns its findings +
   a final `VERDICT: GO | NO-GO` line. **You** persist its returned findings verbatim to
   `review.md` (that's why the reviewer can't quietly rewrite its own verdict).

3. Map the verdict and record it:
   - `GO` → `harness record --gate review --verdict PASS --evidence review.md`
   - `NO-GO` with fixable findings → `harness record --gate review --verdict FAIL:fixable --evidence review.md`
     (the CLI bounces you back to `draft`; address every finding, then re-run this gate).
   - `NO-GO` with a design/scope problem that needs a human → `harness record --gate review --verdict FAIL:escalate --evidence review.md`.

4. Do not edit code inside this skill. If you think you know the fix, that belongs in the
   next `draft` iteration, not here.
