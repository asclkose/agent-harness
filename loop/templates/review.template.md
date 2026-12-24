# Review: <run title>

Reviewer: harness-reviewer (read-only). Method: independently re-derived from evidence; the
executor's summary was not trusted.

## Findings
| severity | claim checked | evidence checked | verdict |
|---|---|---|---|
| blocker/major/minor | <claim> | <run id / file:line / query result> | ENTAILED / CONTRADICTED / UNSUPPORTED |

## Checks
- [ ] Sandbox-before-ship: real run id + SUCCESS + evidence present
- [ ] DQ oracle ran and every check passed; queries assert the actual acceptance criteria
- [ ] No dropped column a downstream consumer requires
- [ ] Join matches > 0 rows (no silent zero-row); grain/PK intact; row-count in≈out
- [ ] No raw PII in output; schema/partition stable
- [ ] Diff small, reversible, nothing prod-facing, no secrets

## Verdict
VERDICT: GO | NO-GO
Escalation: <none | fixable: what to fix | human: why it needs a person>
