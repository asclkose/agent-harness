# Result: <run title>

## What changed
<Diff summary: files/configs touched, the smallest-reversible-change rationale.>

## Diff
<Paste or reference the diff / PR draft. Keep it small and reviewable.>

## Sandbox evidence (REQUIRED — no evidence here ⇒ reviewer NO-GO)
- Deploy: <stage/account, deploy id/log — must be non-prod>
- Run: `<run id>` → `<TERMINAL STATE, e.g. SUCCESS>`
- Counters: rows in `<n>` / out `<m>`; memoryBytesSpilled `<x>`; partitions `<p>`
- Output location: `<s3://... or table>`
- Raw artifacts saved under: `evidence/`

## Gate evidence
- review: `review.md`
- dq: `evidence/dq.json`  (each check: observed vs threshold, with the SQL)
- science/parity: `<evidence/parity.md or "no-op: reason">`

## Residual risks / follow-ups
<Anything the human approver must weigh before shipping. Mark UNVERIFIED items.>
