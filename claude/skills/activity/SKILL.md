---
name: activity
description: Record and read the dated project memory - every code change, learning, and decision with its why. Use at the START of a session to catch up, and at the END of any work to log what changed and what was learned. Also for "what did we do", "why is this like this", "have we hit this before".
---

# Activity

The memory spine. One standard to hold yourself to:

> **An agent that reads nothing but these logs should end up almost exactly caught up — what
> happened, why, how, and what was learned.**

If an entry would not survive that test, it is underspecified. That is not a style preference:
`activity stats` measures it, and eval probe **P7** fails the suite when change entries are missing
their `why` or `how`.

## Read first

**This is now mechanism, not just instruction.** `claude/hooks/activity-catchup.sh` is a
`SessionStart` hook that injects a compact catch-up automatically — because "remember to run
catchup" is a request the model can skip, and this repo's own rule is that anything which must be
true is mechanism. The hook emits no decision, so it cannot collide with a `Stop`/`PreToolUse` gate,
and it is silent outside a repo with an activity store.

Still run these directly when you need more than the injection:

```bash
activity catchup                 # last 14 days
activity catchup --full          # + how and refs
activity catchup --scope bin/wf  # one area
activity catchup --all --full    # everything
activity search "symlink"        # have we hit this before?
```

`activity catchup` is also what to reach for when the user asks "why is this like this" or "did we
try that already". Answering from the log beats re-deriving, and beats guessing.

## Write as you go

```bash
# every distinct code change — one entry per change, not one per session
activity log --kind change --scope bin/wf \
  --summary "resolve workflows dir via realpath" \
  --why "installed as a symlink; abspath resolved to the symlink's dir so it was broken in the only way it is used" \
  --how "os.path.realpath(__file__) plus a test that invokes it through a symlink" \
  --verify "133/133" --ref 849ec85

# a learning gets its own dated file
activity learn --title "Path resolution must use realpath when installed by symlink" \
  --why "what broke or what was confusing" \
  --apply "what to do differently next time" \
  --scope bin --ref 849ec85 --confidence solid

activity views      # regenerate per-directory ACTIVITY.md — run after logging
```

Kinds: `change` `learning` `decision` `run` `eval` `incident` `note`.

### Writing entries that actually work

- **`why` is mandatory on a change.** Not what you did — *what made it necessary*. "fixed the
  parser" is useless; "descriptions using `|` measured 15 bytes instead of 341, understating the
  budget 10x" is recoverable a year later.
- **One entry per distinct change.** A single entry covering a whole session cannot be searched,
  scoped, or attributed.
- **Record the class, not the instance.** "this skill's description was mismeasured" is weak;
  "descriptions must be parsed as YAML including block scalars" is the lesson.
- **`--verify` carries the proof.** A suite count, a command result, an evidence path.
- **Record negative results** as `--kind note`: suspicions investigated and disproved. Without
  them the next agent re-litigates the question, or "fixes" a non-bug.
- **Never hand-edit `ACTIVITY.md` files.** They are generated views of `activity/log.jsonl`, the
  single source of truth. N logs diverge; one log cannot.

## Cross-project memory and preferences

A lesson learned in one project is worthless if it stays there. Project memory lives in the repo;
shared working style and general knowledge go in the **global store** at
`agent-harness/activity/global/`. Work-specific facts and evidence stay in `workcontext/`.
The CLI selects the enclosing git repository; outside a repo it defaults to the harness.
Set `ACTIVITY_ROOT` explicitly when logging for another repository. Generalize lessons
before promotion; never copy work-specific details into the shared store.

```bash
# applies to EVERY project, not just this repo -> G-NNNN in the global store
activity learn --global --title "Unit tests alone miss real behavior" \
  --why "..." --apply "reproduce end-to-end before calling a fix verified"

# a stated preference — a learning you were handed rather than earned
activity pref "Explain conclusion first, then evidence" --why "stated in review"
```

**Use `--global` when the lesson is about how to work, not about this codebase.** Testing habits,
tooling gotchas, review style, explanation preferences. Use the repo-local store for anything
specific to this code. When in doubt, ask — a wrongly-global lesson pollutes every project.

Preferences land in `agent-harness/activity/global/PREFERENCES.md`, dated so a reversal is visible.
`activity ingrain` (run by the `compact` workflow) writes the durable learnings and the preferences into
`activity/global/INGRAINED.md`, which the context pack loads into every session, within its line budget.
All of `activity/` is personal memory: it lives on the user's own branch, never on the generic `main`.

## What did I actually do

```bash
activity report --days 7           # shipped / decisions / problems / learned, by branch
activity report --days 30 --json
```

Built for a human audience — a 1:1, a velocity check, a status update. Every entry carries its
`branch`, `worktree` and `sha`, so the report answers *what was being worked on*, not just *what
changed*.

## Ingraining — the durability ladder

```
note  →  doc  →  rubric  →  test  →  tool
weakest, needs someone to remember     strongest, runs every invocation
```

A lesson that stays a note gets forgotten. Push each one as far right as it will go, then record
where it landed:

```bash
activity bump L-0007                  # it happened again — recurrence is the promote signal
activity promote L-0007 --to test --ref "tests/run_tests.sh: <the assertion>"
```

**Write the mechanism first, then promote.** `promote --to test` with no test written is a lie the
ledger will carry. Recurrence ≥ 3 while still at `note` or `doc` means a check is missing, and
`activity catchup` flags exactly those.

## Compaction

`activity` never loses the reasoning to save space:

```bash
activity digest                        # per-day markdown, survives log pruning
activity archive --month 2026-09       # fold digests into one archive file
activity archive --month 2026-09 --prune   # only after the archive is verified complete
```

`archive` verifies **every** entry id appears in the archive file before it will prune, and refuses
otherwise. Do not work around that. A long log is merely long; a compacted log that lost the *why*
is permanently damaged.

## The two workflows

| Workflow | When | What it does |
|---|---|---|
| `retro` | end of a task, after an incident or a surprise | reproduce → record → **ingrain** → verify catch-up reads correctly |
| `compact` | monthly, or when the log gets long | repair thin entries **before** archiving → digest → promote by recurrence → archive → verify |

`compact`'s `repair` phase runs first on purpose: a change entry missing its `why` becomes
permanently useless once archived, so gaps are filled while the context still exists.

Every state-changing workflow already carries a mandatory `log` phase — that is how tracking stays
universal rather than depending on anyone remembering.
