# Contract-first changes, proportionate plans, and skill checks

**As of 2026-11-03:** reusable workflow guidance adopted at the user's request.
This is generalized engineering practice; project-specific evidence and exceptions
belong in the workspace's configured knowledge base. Apply the relevant section,
not every check to every task. Existing security rules, approval gates, assurance
tiers and review budgets remain binding.

## Contract-first implementation and review

Before recommending a typing or serialization cleanup:
1. Trace the producer, stored payloads and real callers. State the existing contract,
   including null versus absent, empty collections and historical nested shapes.
2. Prefer precise types, but do not replace a tolerant read field with an incomplete
   union that rejects valid historical data. A narrowly justified `Any` is an
   exception, not a blanket policy: document the accepted shapes and why in an
   IDE-visible field/parameter docstring. Keep trust-boundary input validation.
3. Check the **pinned dependency version** for a native field-specific constraint
   or serialization feature before writing a custom validator/callback. Prove its
   behavior with a small executable probe; do not assume the latest docs apply.
4. Preserve existing null/absence behavior unless a contract change is explicitly
   in scope and approved. Blanket null exclusion is not automatically safe. Test
   both historical fields that must remain and new fields intended to be omitted.
5. If the native feature cannot meet the contract, keep the smallest tested custom
   fallback and a short why-comment explaining the compatibility constraint—not
   a narration of the diff or a ticket number.
6. Look for existing shared utilities and actual consumers before duplicating a
   helper. Put it at the lowest appropriate shared layer when reuse is real;
   a one-use local helper does not need a speculative common abstraction.

Review findings need source/caller evidence and a concrete failure or regression
risk, not a rule such as “every Any is wrong” or “remove all nulls.” Reproduce and
triage findings for truth and scope before fixing; defer unrelated cleanup.

## Proportionate planning

For a small, reversible change, start with a short working plan: outcome,
non-goals, intended files/components, behavior examples, verification and open
questions. Do not manufacture a heavyweight design document unless local policy,
risk, or cross-team coordination requires it. Name the engineering and product
or domain decision-makers and show behavior early, before substantial coding;
record requested versus actually received approval separately. A missing decider
is an open blocker to resolve, not implied sign-off.

For layered controls, flags, or overrides, include a complete **behavior truth
table** for the relevant states: enabled/disabled, absent/inherited/default,
conflicting values and resulting effective behavior. Derive precedence and
fail-safe behavior from authoritative requirements; do not invent a hierarchy.
Label current behavior, approved slice and future proposals separately. More
rows in the table do not authorize more implementation scope. Keep all existing
formal-document, human-decision and security requirements where applicable.

## Skill invocation and trust

When trying a recommended review skill, first read its instructions and audit its
side effects. Use a **fresh agent context**, explicitly name the skill and provide
the PR link or local diff, exact repo/head, intent/non-goals, expected output and
relevant rules. Run review-only: no posts, pushes, installation or production
writes without the approvals already required. Check that this invocation is
actually read-only; a skill name alone is not a safety boundary.

Start with a bounded correctness smoke case and a known oracle, not a full new
review loop on every PR. If it fails, distinguish wrong invocation/version or
missing context from a skill defect; record the command/prompt, input/head,
expected versus observed result and failure category. Compare with the existing
workflow on the same input and model before claiming improvement. A smoke pass
is **not adoption evidence**: broad adoption still requires `eval-tool`'s existing
comparison, audit, controlled A/B measurements and explicit verdict. Do not
install a second framework merely to try a skill, increase review-pass limits,
or prefer a home-built workflow because it feels more familiar.
