# Task spec: <short title>

## Goal
<One or two sentences: what should be true when this is done.>

## Context / where it lives
<Module(s)/service, pipeline/job, DAG, tables. Link repo paths/permalinks. Mark anything you're
unsure of as UNVERIFIED so the loop resolves it in trace_locate.>

## Acceptance criteria (falsifiable — each becomes a DQ-oracle check)
- [ ] <criterion 1 as a checkable assertion, e.g. "output row count for na_us ≥ N">
- [ ] <criterion 2, e.g. "join matches > 0 rows (no zero-row bug)">
- [ ] <criterion 3, e.g. "dedup: one row per (a, b, marketplace)">
> "works" / "looks right" are not criteria. Each must be a query + threshold.

## Sandbox / alpha target
<The non-prod stage/account/profile to deploy + test against. If unknown, STOP and ask —
this is the one blocker worth asking about, because it gates prod safety.>

## Out of scope / do not touch
<Prod promotion, unrelated pipelines, anything the human must own.>

## Known risks / open questions
<List; mark UNVERIFIED. The loop will try to close these.>
