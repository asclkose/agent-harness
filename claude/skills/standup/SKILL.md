---
name: standup
description: Morning catch-up on a multi-repo workspace - what changed, what is in flight, what needs attention, and what I was doing yesterday. Use when asked to catch me up, for a standup, a status check, or at the start of a work session.
---

# Standup

Reconstruct working state after time away. Read-only: report, never fix, unless asked.

## Gather (run these in parallel, they are independent)

1. `git-summary "$WORKSPACE"` — every repo, branch, dirty state, unpushed commits
2. `wt status` in any repo with worktrees — which pools are live vs leaked
3. `tokens --days 3 --by day` — spend trend, and whether something ran away overnight
4. `agent-doctor --quiet` — new conflicts since last time
5. Recent activity: `git -C <repo> log --oneline --since=3.days --all` for repos flagged dirty
   or ahead
6. Yesterday's context: check the memory directory and any `.review/` or run-state directories
   for in-flight work

Default `$WORKSPACE` to the parent of the current repo, or ask once if ambiguous.

## Report

Lead with what needs a decision. Keep it under ~20 lines unless there is genuinely more.

```
## Needs you
- <repo>: 2 unpushed commits on <branch>, last touched 3 weeks ago — still wanted?
- <repo>: uncommitted changes in a worktree slot claimed by a dead process

## In flight
- <repo> @ <branch>: <what the recent commits were doing>

## Quiet
<n> repos clean and up to date.

## Housekeeping
- <n> idle worktrees reclaimable (`wt clean`)
- tokens: <n>M over 3d, <trend vs prior>
```

## Rules

- **Distinguish stale from in-flight.** A branch with unpushed commits from three weeks ago is a
  decision to make; one from this morning is work in progress. Always report the age.
- **Never say "everything looks good" without having checked.** Name what you checked.
- **Do not commit, push, rebase, or clean anything** during a standup. Offer it as a next step.
- If a tool is missing, say which and continue with the rest rather than aborting.
