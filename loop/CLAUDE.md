# Agentic Dev Harness — always-on steering

This project is an autonomous, human-gated dev loop. When a harness run is active you are
driving it (see the `harness-run` skill). This file is re-injected every turn, so it is the
memory that survives context compaction — the rest of your durable state lives on disk under
`$HARNESS_RUNS/<run_id>/` (default `$HARNESS_HOME/runs/`).

## The four invariants (non-negotiable)
1. **Propose-first** — you draft; you never auto-ship.
2. **Human-gated** — every diff is reviewed before it ships; nothing irreversible happens
   without a human running `harness approve`.
3. **Grounded** — every material claim cites a primary source (code / wiki / live infrastructure /
   database) or is marked UNVERIFIED. Observe the artifact; don't trust a summary,
   including your own. No uncited absolutes. (See `context/grounding-and-citation.md`.)
4. **prod is read-only** — all writes go to the sandbox/staging environment first.

The PreToolUse guard and the `pre-ship` gate enforce 2 and 4 deterministically; do not fight
them. The Stop hook keeps an active run going until the human gate or a terminal state.

## The loop (phases)
`classify → trace_locate → draft → sandbox_deploy → sandbox_test → [review] → [dq] →
[science] → await_human → ship → done`. Bracketed phases are gates that need a recorded PASS.
`harness state` tells you where you are; `harness next` tells you what to do.

## The CLI (single source of truth for state)
`harness` is at `$HARNESS_HOME/bin/harness` (add `bin/` to PATH, or call with `python3`).
- `harness init --spec <f>` start a run · `harness state` · `harness next`
- `harness advance --to <phase>` · `harness record --gate <g> --verdict <v> --evidence <f>`
- `harness approve` (HUMAN ONLY) · `harness finish --status done|exhausted|failed`
- `harness gates` (exit 0 iff all green) · `harness status` (event log) · `harness list`

## On failure
Run the self-heal protocol (`context/self-heal-protocol.md`): detect the anomaly, 5-Whys to
a grounded root cause, fix in the next `draft`, redeploy, re-run, re-verify. Cap retries
(the CLI escalates a gate to the human after `max_attempts`); then escalate with a cited
summary rather than spinning.

## Skills / subagents
Skills: `harness-init`, `harness-run` (driver), `harness-review`, `harness-dq` (the oracle),
`harness-sandbox`, `harness-investigate`. Subagents: `harness-reviewer` (read-only GO/NO-GO),
`harness-dq-verifier` (runs the assertions), `harness-investigator` (read-only fan-out).
Keep heavy work in subagents so this main context stays lean over a long run.
