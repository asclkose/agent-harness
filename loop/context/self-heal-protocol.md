# Self-heal protocol (mandatory on any failure)

When a step fails — a bad deploy, a red run, a gate NO-GO, a failed assertion — do not
retry blindly. Run this, then fix in the next `draft`.

## Step 0 — Anomaly detection (before you conclude anything)
Check the layered signals, not just the error string:
- per-segment null rates and distribution drift (>10% vs baseline)
- grain / primary-key integrity (no unexpected fan-out or collapse)
- row-count in vs out (silent data loss)
- downstream-contract: are the columns/types a consumer requires still present?
- scale vs code: is this volume (compare a passing sibling run) rather than a defect?

## Steps 1–5
1. **5-Whys to a grounded root cause** — trace the failure through the lineage; cite the
   run id / log line / query that proves the cause. Distinguish *scale* from *code* from
   *data* from *config*.
2. **Ground the fix in prior knowledge** — check `plan.md` / the knowledge base for whether
   this failure mode is known; reuse the known remedy.
3. **Fix → redeploy (sandbox) → re-run → re-validate** — the smallest change that addresses
   the root cause; then back through sandbox_test and the gates.
4. **Write the learning back** — append the failure mode + fix to `plan.md` so a later
   iteration (or session) doesn't rediscover it.
5. **Attempt cap** — the CLI counts fixable attempts per gate and escalates to the human
   gate after `max_attempts`. When you hit it, stop and escalate with a cited summary. Do
   not spin.

## Guardrails
Sandbox only for writes; prod is read-only; code fixes are human-gated deploys. A failed
sandbox run is information, not an emergency — never mark anything green without an observed
successful run + its evidence.
