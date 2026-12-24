---
name: harness-investigate
description: Read-only parallel investigation — fan out several harness-investigator subagents over independent slices (code, lineage, live data, prior findings), then synthesize a grounded answer. Use at trace_locate, for root-cause work, or any wide read where you need the conclusion not the file dumps.
---

# harness-investigate — parallel read-only fan-out

Wide investigations collapse from hours to minutes when independent slices run at once —
and it is safe because **every branch is read-only**. The single writer path stays serial
and goes through the reviewer gate.

## When to fan out
Use fan-out when the question splits into ≥ 3 independent read-only slices. For a data
pipeline, the usual slices are:
- **code tracer** — where does the field/logic live; how is the DAG/job wired?
- **lineage** — upstream/downstream tables and columns (your data catalog).
- **live measure** — an read-only SELECT that quantifies the thing (counts, diffs, null rates).
- **prior findings** — the run's `plan.md`, the knowledge base, past tickets/CRs.

## How
1. Spawn several **`harness-investigator`** subagents in one message (so they run
   concurrently), one per slice, each with a tight prompt and its slice only.
2. Each returns a short, **cited** finding — no file dumps.
3. Synthesize into `plan.md`: the answer, the evidence for each part, and any conflicts.
   Mark anything you could not verify as UNVERIFIED.

## Rules
- Read-only only. No branch may deploy, edit, or write outside the run dir.
- Prefer observing the artifact (run the query, read the file) over reasoning from memory.
- If two slices disagree, surface the conflict; do not average it away.
