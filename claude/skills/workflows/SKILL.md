---
name: workflows
description: Pick and run a named workflow with count-based loops - investigate, spec, implement, implement-fast, judge, gated, clean-workspace, sync-repos, context-diet, eval-tool. Use at the START of any non-trivial request to choose the right pipeline, for workspace hygiene or repo syncing, and whenever asked to loop a check a fixed number of times.
---

# Workflows

Different work has different shapes. Answering a question is not building a feature; building a
feature quickly is not building it carefully. `wf` makes that choice explicit and then holds you
to it.

**Loops are counted, never timed.** "Run the judge 3 times" is a budget you can reason about;
"loop for 10 minutes" is not. Every loop has a `max_iterations` and an `until` condition.

## Choose the workflow first

Do this before any research or edits, and **say which one you picked and why in one line.**

| Signal in the request | Workflow |
|---|---|
| a question · "how does X work" · "why is Y slow" · "where is Z" · triage | `investigate` |
| "design X" · "write a spec" · "how should we build Y" · requirements unclear | `spec` |
| "add X" · "fix Y" · "refactor Z" — correctness matters | `implement` |
| "quick" · "just" · a typo, log line, comment, doc edit, version bump | `implement-fast` |
| "review this" · "check for errors" · "is this good" · code you did not watch being written | `judge` |
| a PR link (someone else's) + "review" · "should I approve" | `pr-review` |
| "start a project" · "plan this project" · "break this into tickets" | `project-plan` |
| multi-file · schema/API/infra · needs sandbox deploy · must run unattended for hours | `gated` |
| "clean up" · hygiene · startup feels slow · agent-doctor reports bloat | `clean-workspace` |
| "sync everything" · "rebase my repos" · after time away · repos behind | `sync-repos` |
| resident context too big · low config-health grade · after adding skills/MCP | `context-diet` |
| "should I install X" · "is this better" · evaluating a tool, skill, or architecture | `eval-tool` |

The router hook (`claude/hooks/workflow-router.sh`) usually picks for you: it injects a
`[workflow-router]` block naming the workflow when a prompt carries a link or ticket plus intent.
Follow it unless the request clearly says otherwise.

When two fit, prefer the more thorough one and say you did. When the user explicitly asks for
speed, honor it — but `implement-fast` has a `refuse_if` list, and if the change matches any item
you must stop and say it needs `implement`. **Never silently downgrade assurance on a risky
change.**

## Size it, estimate it, then run it

```bash
wf tier --range origin/master...HEAD --repo <repo>   # suggested tier T0-T3 + why
wf past implement --tier T2 --like "retry cap ingest"   # similar past runs + how long they took
# YOU judge the range from those and the task; tell the user BEFORE starting, then:
wf start implement --tier T2 --task "add retry cap to the ingest worker" --estimate "20-45m" --basis "2 similar T2 runs took 25-35 m"
wf next                                 # what to do now — call this constantly
```

**Tiers** (`config/tiers.json`): T0 no behavior change · T1 one small fix with tests · T2
multi-file, LLM-facing text, customer-visible · T3 auth/tenancy, schema/proto, deploy order,
lockfiles. Raise freely; lowering below `wf tier`'s suggestion needs a stated reason. The tier
changes which phases run and each loop's budget.

**Always tell the user the tier and your time estimate before starting work.** wf keeps the
record of past runs; the estimate is yours (2026-11-04). `wf status` warns once you pass your high
end; past twice it, stop and ask.

Then, per phase:

| Situation | Command |
|---|---|
| phase satisfied → move on | `wf pass --note "..."` (gates: `--evidence <file or text>`) |
| loop phase, one pass done, not yet satisfied | `wf iterate --evidence findings.json --note "pass 1: 2 findings"` |
| a human accepted a gate without evidence | `wf pass --override "<who and why>"` |
| cannot satisfy it → human | `wf fail --note "..."` |
| where am I | `wf status` · `wf log` |

`wf next` prints the phase instruction, whether it is a gate, whether it needs a **fresh context**,
and how many loop passes remain. State is on disk in `.wf/`, so after a compaction just run
`wf next` again instead of re-deriving where you were.

**Gates need evidence** (exit 4 = refused). Findings JSON: `{"findings": [{severity:
critical|high|medium|low|info, file, line, claim, evidence, status?, reason?, verdict?}]}`.
`findings-clean` gates refuse open findings above `low`; `findings-verified` gates need a
verdict on every finding from a separate verifier.

## Persisting what reviews learn

The workspace config (`wf config`) names a **knowledge base** (rules every review and change
applies, by path) and a **misses log** (what a review missed and who caught it). `implement`,
`judge` and `pr-review` read both at the start and write to them in their `capture` phase. A
user preference that holds everywhere goes to `activity pref`; a general lesson to
`activity learn`. Check a "rule" is not a one-off before recording it.

## Destructive workflows

`clean-workspace`, `sync-repos`, and `context-diet` change or delete things. Three rules:

- **`clean-workspace` has a `confirm` human gate. Nothing is deleted before it**, and the execute
  phase may touch only what was approved — not one item more.
- **Prefer the tool that owns the thing** over raw `rm`: `wt clean` for slots, `git branch -d`
  (never `-D`), `codeburn optimize --apply` for config so it is journaled and undoable.
- **`sync-repos` never force-pushes, never touches a dirty tree, and aborts a rebase it cannot
  finish** rather than leaving a repo mid-rebase. A repo left behind is fine; a repo left broken
  is not.

## Loop discipline

- **`iterate` after every pass that did not satisfy the `until` condition** (and only then: a clean
  pass goes straight to `wf pass`). Never do three judge rounds and record one.
- **`pass` early when the condition is met.** A 3-iteration budget is a ceiling, not a quota — one
  clean judge pass ends the loop.
- **When the budget exhausts, `wf iterate` exits 3 and prints the workflow's `on_exhausted`
  guidance. Stop and escalate.** Do not edit the workflow file to raise the budget so a red gate
  goes green. A budget hit is a signal that the change is not converging.
- **A fresh-context phase means a new subagent, every pass.** Reusing the context that just fixed
  something defeats the point — it will rationalize its own work.
- **A fixer never marks its own gate passed.** Fix, then re-dispatch the gate.

## Maintenance cadence

`clean-workspace` and `context-diet` are worth running when startup feels slow or `agent-doctor`
warns. `sync-repos` after time away. `eval-tool` before adopting anything — including your own new
workflows and skills.

## The two loops you will use most

**`test` (max 5)** — run the real suite, then exercise the change end-to-end. Record the command
and output each pass. Unit tests passing is not evidence the behavior works.

**`judge` (max 2)** — LLM-as-judge. Pass 1 runs three reviewers in parallel (happy path, edge cases,
chaos testing; Opus 5.5, medium effort); true, in-scope findings get fixed; pass 2 is one fresh judge.
Each reviewer runs in a fresh context, gets the diff and the
stated intent and returns typed findings `{severity, file:line, claim, evidence}` — never a prose
verdict. Read-only is enforced by **tool allowlist**, not by instruction. Auto-fix only unambiguous
defects; escalate anything ambiguous or product-affecting rather than deciding it.

## Composing

Workflows are meant to chain, one per turn of the conversation:

```
spec  →  (human decides)  →  implement  →  judge      # the careful path
investigate  →  spec  →  gated                        # unknown territory, big change
implement-fast  →  judge                              # fast, then verified anyway
```

`gated` **delegates** to `agent-loop` — it does not reimplement the gate stack. Once handed off,
`agent-loop` owns phase state, the typed gates, the prod guard, and the human approval gate.

## Adding a workflow

Drop a JSON file in `workflows/`. Required: `name`, `description`, `when`, `phases[]`. Each phase
needs `id` and `do`; optional `gate`, `loop {max_iterations, until}`, `fresh_context`, `human`.
Add `refuse_if` when the workflow trades away assurance, and always write `on_exhausted` — the
guidance printed when a budget runs out is the most important line in the file.
