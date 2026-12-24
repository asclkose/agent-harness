# Grounding & citation

Every material claim is either **cited to a primary source** or explicitly marked
**UNVERIFIED**. This is the discipline that keeps a long autonomous run from compounding a
wrong assumption (the "~a couple thousand edges" that was really ~700M).

## Rule
- Before you state something as true, verify it against a primary source and cite it inline.
- If you can't ground it, label it `UNVERIFIED` and either go get the evidence or flag it.
- **Observe the artifact.** Run the query, read the file, re-fetch the run — do not reason
  from memory, and do not trust another agent's (or your own earlier) summary.
- **No uncited absolutes** — "always", "never", "guaranteed", "100%".

## Source tiers (strongest first)
1. Live system of record — a query result, an actual run's terminal state + counters, an
   cloud/data-catalog API response (cite the run id / query / resource).
2. Source code at a specific ref — `file:line` on a named branch/commit.
3. Owned docs / wiki / design docs / ADRs (cite the URL or path).
4. Tickets / CRs / prior run evidence in this run's `plan.md` and `evidence/`.
5. General knowledge — lowest trust; must be labeled and, for anything load-bearing,
   upgraded to a higher tier before it gates a decision.

## In practice
- The DQ oracle's `observed` values must each come from a query you actually ran, with the
  SQL recorded in `evidence/dq.json`. No query ⇒ the check is UNSUPPORTED ⇒ gate fails.
- The reviewer re-derives from evidence artifacts, not from `result.md`'s prose.
- `hooks/inject_grounding.sh` re-states this each turn; `lib/lint_slop.py` + `pre-ship` catch
  mechanical tells. The semantic judgment — is this claim actually entailed by its cited
  source — is yours.
