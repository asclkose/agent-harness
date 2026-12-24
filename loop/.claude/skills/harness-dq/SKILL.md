---
name: harness-dq
description: Run the verification oracle for the active run — the deterministic data/SQL assertions that decide whether the output is actually correct. Dispatches harness-dq-verifier, writes evidence/dq.json, records the dq gate. This is the part no generic tool gives you; it is the loop's real correctness signal.
---

# harness-dq — the verification oracle

This gate is the whole point. A green build and passing unit tests do **not** prove the change
produced *correct output*. The oracle is a set of **falsifiable assertions** derived from the
spec's acceptance criteria — each returns pass/fail **and the observed value** as evidence.

The oracle is whatever can decide correctness for *your* domain, run read-only:
- **data / pipeline** → SQL assertions over the output (row counts, contract, dedup, freshness)
- **service / API** → probe the deployed staging endpoint; assert status, schema, latency
- **library / CLI** → run the real binary on fixtures; assert exit code + golden output
- **infra** → describe the deployed resources; assert the intended shape (no drift)
Whatever it is, the rule is the same: **observe the artifact, record the number.**

## How to run it
0. **Workspace wiring.** Before anything else, read this workspace's loop files: `<harness>/bin/wf config` → `loop` gives the guard profile, build map, verification oracle, reviewer traps and runs directory (`$HARNESS_RUNS`). Those files override the generic examples in these skills. Use its oracle file's check set for this change type; the data-pipeline set below is a worked example for that domain.
1. Read the acceptance criteria in `plan.md` and the checks defined for this task
   (`references/checks.md` if present).
2. Dispatch the **`harness-dq-verifier`** subagent. It runs each assertion as a **read-only
   SQL query** (SELECT only) and writes a machine-readable result to `evidence/dq.json`:
   ```json
   {"checks": [
     {"name": "coverage", "pass": true,  "observed": 0.994, "threshold": 0.99, "query": "...", "note": ""},
     {"name": "join_match_guard", "pass": false, "observed": 0, "expected": ">0", "query": "...", "note": "date-format zero-row bug"}
   ], "all_pass": false}
   ```
3. Record the gate:
   - all checks pass → `harness record --gate dq --verdict PASS --evidence evidence/dq.json`
   - a fixable data/logic defect → `FAIL:fixable` (bounces to draft — fix the query/logic, re-run)
   - an upstream/data problem needing a human → `FAIL:escalate`.

## Assertion pattern (write one skill/check per acceptance criterion)
Each check is: a named SELECT, a threshold/expectation, pass/fail, and the observed value
recorded as evidence. Keep queries partition-pruned and cheap.

## Worked example — a data-pipeline job (the archetype)
A reusable check set for "job reads upstream tables, joins, writes an output table". Every one of
these has caught a real bug in practice; adapt names/thresholds to your schema.

| check | assertion (fails the gate if false) |
|---|---|
| `output_contract` | output has exactly the promised columns/types + partition keys |
| `success_marker` | the job's completion marker exists (no marker ⇒ NO-GO, the run didn't finish) |
| `join_match_guard` | **each join matches > 0 rows** — the single highest-value check; a type/format mismatch (e.g. `'YYYY-MM-DD HH:mm:ss'` vs date-only) silently matches **zero** rows while the build stays green |
| `no_silent_loss` | `rows_out` vs `rows_in` within tolerance (catches a dropped filter or a partial write) |
| `grain_unique` | exactly one row per intended primary key (catches duplicate fan-out) |
| `dedup_applied` | after dedup, no key appears twice (verify the dedup actually fired) |
| `coverage` | % of driver rows successfully enriched ≥ threshold (catches an upstream gap) |
| `null_rates` | per-column null rate within band vs baseline (catches a renamed upstream column) |
| `magnitude_band` | row/edge counts land in an expected band — **derive the band from a real query, not an assumption** |
| `freshness` | all inputs share the intended snapshot date; no stale partition |
| `scope_filter` | a scoping predicate yields the expected share (e.g. "region filter keeps ~3%") |

```sql
-- several checks in one cheap, partition-pruned pass
SELECT count(*)                                    AS rows_out,
       count(*) - count(DISTINCT <pk>)             AS dup_keys,
       count_if(<join_key> IS NULL)                AS unmatched,
       count_if(<required_col> IS NULL OR <required_col> = '') AS empty_required
FROM   <output_table>
WHERE  <partition_col> = '<run_date>';
-- pass iff dup_keys = 0 AND empty_required = 0 AND rows_out in band AND unmatched <= tolerance
```

Store the actual SQL under the run's `references/queries/` so the reviewer can re-read exactly
what was asserted. **Two rules learned the hard way:** derive every threshold from a real
measurement before the run (no goalpost-moving afterwards), and treat a check you couldn't run
as `UNSUPPORTED` — which fails the gate — never as a pass.
