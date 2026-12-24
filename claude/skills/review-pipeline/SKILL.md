---
name: review-pipeline
description: Validate finished work before it ships - adversarial review in a fresh context, end-to-end test with recorded evidence, risk assessment, evidence document. Routes to the agent-loop harness for substantial or unattended work. Use when a change is implemented and needs checking, or before opening a PR.
---

# Review pipeline

Makes "I did not read this diff" a defensible decision instead of a lazy one: low-risk changes
earn that by passing gates with recorded evidence; high-risk changes get escalated to a human.

## Whose code is it?

- **Someone else's PR** → the `pr-review` workflow, not this skill. It never posts; the human
  writes and posts the review.
- **Your own change** → this skill, sized with `wf tier`: T0 → `implement-fast`; T1/T2 → the
  light tier below (or `implement`, which carries the same stages as gates); T3 → the harness tier.
- Use the workspace's own reviewers too (`wf config` → `external_reviewers`): a second-opinion
  skill on the diff, a security review at T3, and the bot reviewer's fix loop once a push is
  approved. Anything they catch that this pipeline missed goes in the misses log.

## First: pick the tier. Do not build a second state machine.

If `agent-loop` is available (a `.harness/` directory in the project, or
the in-repo `loop/` directory), **it already implements the gated pipeline** — a durable
state machine, typed gate verdicts, a read-only reviewer subagent, a PreToolUse guard, a Stop-hook
loop engine, and a ship-time gate. Use it. Re-implementing those stages inline would be a
duplicate of a better mechanism.

| Situation | Tier | What to run |
|---|---|---|
| Multi-file change, schema/API/infra touched, needs sandbox deploy, or must run unattended for hours | **harness** | `harness init --spec <f>` then the `harness-run` skill; see `.harness/docs/ARCHITECTURE.md` |
| Single-purpose change, tests exist, one sitting, you just want it checked before a PR | **light** | the stages below |
| No `agent-loop` present and the change is substantial | **light**, and say so | run below, and note that the harness would give durable state + a human gate |

Announce which tier you picked and why in one line. Never silently downgrade a schema or auth
change to the light tier.

## Invariants (both tiers)

1. **Run in an isolated worktree.** Never validate in the live tree — a failed run must not leave
   the user's working copy broken. Use `wt` (see `workspace-tools`).
2. **Adversarial review runs in a FRESH context.** Dispatch a subagent. An agent reviewing its own
   work in the same context rationalizes it instead of finding the bug.
3. **The reviewer cannot fix.** Enforce by tool allowlist, not by instruction — a reviewer that
   *can* edit will fix-and-pass. Reviewing and fixing are separate dispatches.
4. **Gate verdicts are typed, never prose:** `{PASS | FAIL:fixable | FAIL:escalate, evidence[]}`.
   `FAIL:fixable` routes to a bounded fix step; the fixer **may not mark its own gate PASS** —
   re-dispatch the gate. `FAIL:escalate` stops for a human.
5. **Evidence is per claim, not per change.** Each assertion gets its own artifact: a command and
   its output, a test name, a screenshot, a log excerpt.
6. **Escalate, don't decide.** Only unambiguous defects get auto-fixed.
7. **Never `git push`, open a PR, or force-push without explicit approval.**

## Contract checks and current review budget

**As of 2026-11-03:** read [Contract-first implementation and review](../../../docs/CHANGE-CHECKS.md#contract-first-implementation-and-review) before reviewing types, serialization or helper placement. Add applicable checks to the reviewer brief; evidence beats blanket typing/null-cleanup rules. For an unfamiliar skill, use the same guide’s **Skill invocation and trust** section.

**Review dispatches remain capped at two passes** under the current canonical workflow policy: first the three parallel happy-path/edge-case/chaos reviewers, then one fresh judge only if required. This limits review passes; the historical three-fix-round ceiling below is not permission for a third review pass. If another review is needed after the budget, stop and escalate. Fix only reproduced, in-scope findings; keep unrelated cleanup as follow-ups. Existing read-only tool restrictions and human approval gates still apply.

## Light-tier stages

Run in order. A failing stage routes to Fix, then the stage re-runs.

| # | Stage | What it does | On fail |
|---|---|---|---|
| 1 | **Scope** | `git diff --stat`, `git status`. State the intent in one sentence, derived from the session, task, or commits. | stop, ask |
| 2 | **Isolate** | `wt` for a worktree; commit the change there. | stop |
| 3 | **Rebase** | Rebase onto latest upstream; resolve conflicts *now*, not at merge time. | escalate |
| 4 | **Review** | Read-only subagent gets the diff + stated intent. Returns typed findings `{severity, file:line, claim, evidence}`. | → Fix |
| 5 | **Fix** | Auto-fix only unambiguous defects (wrong operator, missing null check, off-by-one, unhandled error, dead code). Record each. Max 3 rounds, then escalate. | escalate |
| 6 | **Test** | The project's real test command, then exercise the change **end-to-end** as close to real user experience as the project allows. Record command + output. A passing unit suite is not evidence the behavior works. | → Fix |
| 7 | **Lint** | Project linter and formatter. | → Fix |
| 8 | **Risk** | Classify (below). | — |
| 9 | **Evidence** | Write `.review/<UTC-timestamp>/EVIDENCE.md`. | — |
| 10 | **Report** | Intent, tier, risk, per-stage verdicts, auto-fixes, escalations, what the human must still decide. Stop here. | — |

## Risk classification

**High** if any hold; otherwise **low**:

- touches auth, credentials, secrets, permissions, or crypto
- changes a data schema, migration, or anything that can lose data
- changes a public API, CLI contract, or wire format
- touches concurrency, locking, retries, or error handling on a critical path
- deletes or rewrites more than it adds
- no test covers the changed behavior
- the reviewer escalated anything

Low → report evidence and stop; the human need not read the diff.
High → say plainly a human must read it, and name which hunks and why.

### Guards get a specific check

If the change touches a guard, allowlist, denylist, or policy check, verify it is **verb-anchored**:
it must match on the *mutating verb* plus the sensitive target, never on the mere appearance of an
environment name. A rule that matches a bare `--context prod` or `prod` token also blocks prod
*reads*, which silently disables the ability to inspect prod — the one thing that must keep
working. Require a regression test in both directions: the mutating verb blocked, the read allowed.
Treat a guard change with no negative test as `FAIL:escalate`.

## Evidence document

`.review/<UTC-timestamp>/EVIDENCE.md`:

```markdown
# Review evidence — <one-line intent>

**Tier:** light | harness   **Risk:** low | high   **Reviewed:** <UTC>   **Base:** <upstream>@<sha>

## Gates
| Gate | Verdict | Evidence |
|---|---|---|
| rebase | PASS | 0 conflicts |
| review | PASS | 2 findings, 2 auto-fixed, re-dispatched |
| test   | PASS | 41 passed, 0 failed |
| e2e    | PASS | Evidence 3 |
| lint   | PASS | |

## Claims and evidence
1. **<claim>** — `<command>` → <result>. <artifact path>

## Auto-corrections applied
| File:line | Change | Why | Confidence |
|---|---|---|---|
| src/a.py:88 | `<=` → `<` | off-by-one; loop overran on empty input | high |

## Escalated to human
- **<file:line>** — <what is ambiguous, and the options>. Not decided.

## Not covered
- <what this pipeline did NOT verify>
```

"Auto-corrections applied" and "Not covered" are load-bearing. A pipeline that silently fixes
things is worse than no pipeline, because it teaches misplaced trust.

## Running unattended

State up front which stages will run and that you will stop at stage 10 without pushing. Then run
through without asking between stages — interrupting each one defeats the purpose. Stop and ask
only if: a gate escalates, fixes hit 3 rounds, the tests were already failing before your change,
or you cannot determine the intent.
