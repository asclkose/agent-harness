# agent-harness

<div align="center">

**One shared working layer for your coding agents: the same rules, memory and gated workflows in every Claude Code and Pi session.**

Agents stop starting from zero, stop calling work done without evidence, and stop repeating last week's mistake.

![Python and bash](https://img.shields.io/badge/python%20%2B%20bash-stdlib%20only-3776AB?logo=python&logoColor=white)
![No dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Claude Code](https://img.shields.io/badge/Claude%20Code-supported-D97757)
![Pi](https://img.shields.io/badge/Pi-supported-111111)
![Reversible install](https://img.shields.io/badge/install-reversible-2ea44f)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

[Why](#why) · [How it works](#how-it-works) · [Quick start](#quick-start) · [Workflows](#workflows) · [Commands](#commands) · [Architecture](docs/ARCHITECTURE.md)

</div>

---

## Why

Coding agents are capable and forgetful. Each session starts cold, confidence stands in for evidence, and a lesson learned on Monday is gone by Wednesday. Most fixes add more prompt text and hope the model complies. This harness adds **mechanism** instead: anything that must be true is enforced by code, and only the parts that need taste are left to the model.

| The problem | What the harness does |
| :--- | :--- |
| Every session starts with amnesia | A **context pack** arrives in the first message: your rules, preferences, ingrained learnings, the workflows and recent activity. If it's missing, the agent is told to say so |
| "Looks done" isn't done | **Named workflows** with gates that need evidence and loops that are counted, never timed. Hitting a loop budget means escalate, not try again |
| The same mistake, twice | A dated **activity log** of what was done and why, and **learnings** that get ingrained into the standing rules |
| One reviewer, one blind spot | **Review agents** in parallel (happy path, edge cases, chaos), then a judge and a verifier. At the highest tier, an auditor checks the run itself |
| Guessing which process to use | A **workflow router** reads your prompt ("review this PR", "fix APP-123") and suggests the workflow, or stays silent |
| Your memory leaking into a shared repo | `main` stays generic, your memory lives on **your branch**, and `publish-check` gates every push to a public remote |
| Plugins quietly eating your context | `agent-doctor` measures what every hook, skill and MCP server costs, and flags the ones you never use |

> [!NOTE]
> The idea behind it: attention is the scarce resource, not compute. Spend yours at the two ends of a task (deciding what to build, and deciding whether it's good enough) and let mechanism cover the middle. More in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## How it works

```mermaid
flowchart TD
    S([New session]) --> C[context-pack: rules, learnings, recent activity]
    P([Your prompt]) --> R[wf-route suggests a workflow]
    C --> A((Agent))
    R --> A
    A --> W[wf workflow: spec, implement, judge]
    W --> G{Gate: evidence, review agents, final verification}
    G -->|fix it, counted loop| W
    G -->|pass| D[Done and logged]
    D --> L[Activity log and learnings]
    L -.->|ingrained| C
```

**What's in the box**

```
bin/        the CLIs (wf, activity, context-pack, branch-sync, ...)
workflows/  14 workflow definitions (JSON)       config/   tiers, terminal/editor config
claude/     standing rules, skills, hooks, review subagents
pi/         the Pi extension (context pack + router)
install/    wire.py: Claude Code / Pi wiring for install.sh
loop/       the gated engine (self-contained)     tests/    run_tests.sh, eval probes
docs/       ARCHITECTURE, WORKFLOWS, HOST-SETUP   research/ design notes
```

## Quick start

```bash
mkdir -p ~/ws && cd ~/ws                     # the workspace: the folder that holds agent-harness/
git clone https://github.com/asclkose/agent-harness && cd agent-harness
./install.sh --dry-run                       # see every change first
./install.sh                                 # or: ./install.sh --only claude,pi,bin
git switch -c "$USER"                        # your branch: your memory goes here, never on main
bin/branch-sync --init && bin/branch-sync --install-hook
cp harness.config.example.json ../harness.config.json   # optional: wire in your repos and notes
bin/agent-doctor                             # confirm nothing conflicts
```

Then start Claude Code or Pi anywhere: the first message of every session already carries the
"Harness + work context pack". If it is missing, the agent is told to say so.

`install.sh` is idempotent and reversible (`./install.sh --uninstall`). It symlinks config, so a
`git pull` updates your live setup; it appends marker blocks to shell/tmux config instead of rewriting
them, and backs up anything real in the way to `*.pre-agentic-workflow`. Steps no script can do (the
notification hooks, terminal toggles) and host quirks are in [docs/HOST-SETUP.md](docs/HOST-SETUP.md).

## How it plugs in

| Agent / piece | What wires it | What it gets |
|---|---|---|
| **Claude Code** | `install.sh --only claude`: links `claude/skills`, `claude/hooks`, `claude/agents` (the reviewers) into `~/.claude/` and edits `settings.json` in place (parsed, backed up once, only harness entries swapped; invalid JSON is refused untouched) | 14 SessionStart hooks that print the context pack in parts (Claude Code caps each hook at 10,000 characters), the router and a change notice on every prompt |
| **Pi** | `install.sh --only pi`: a one-line extension in `~/.pi/agent/extensions/` that loads `pi/harness-context.ts` from this clone, and the reviewer copies (`pi/agents`) into `~/.pi/agent/agents/` | the pack as system-prompt sections (rebuilt when a source file changes), the router on every prompt |
| **CLIs** | `install.sh --only bin` links them into `~/.local/bin` (or call `agent-harness/bin/<tool>` directly) | `wf`, `activity`, `brief`, ... |
| **Your workspace** | `../harness.config.json`, from [harness.config.example.json](harness.config.example.json) | where your notes live (`activity_root`), the repos you change and how to make worktrees there, ticket prefixes, tier signals, team rules, review files, words that must never leak into the harness |

Prefer not to touch `~/.claude` or anything else in `$HOME`? `./install.sh --workspace [DIR]` (DIR
defaults to the folder holding this clone) puts the same skills, hooks, reviewer agents and settings
entries in `<workspace>/.claude/`, and the Pi extension and reviewer copies in `<workspace>/.pi/`.
They apply to sessions started in that folder; Pi asks you to trust it first. The shell, editor and
PATH parts live in `$HOME` by nature, so `--workspace` refuses them; call `agent-harness/bin/<tool>`
by path instead. `./install.sh --workspace [DIR] --uninstall` reverts it.

**The context pack** (`bin/context-pack`) is one document built from files: the brief, `claude/AGENTS.md`,
your ingrained learnings and preferences, the workflows, recent activity, and, if you configured a work
folder, its rules, `NOW.md`, open `TODO.md` items and project index. Without a work folder it carries
the harness only, with a one-line note instead of alarms. A section that is configured but unreadable
shows as `[unavailable: ...]`, and the agent must tell you.

## Your memory and your branch

Everything the harness records while you use it is **personal**: `activity/` (the dated log,
learnings, `activity/global/PREFERENCES.md`, `activity/global/INGRAINED.md`) and the generated
`*/ACTIVITY.md` views. The list is [`.personal-paths`](.personal-paths).

- **`main`**'s files carry none of it, so a fresh clone starts with no one else's memory loaded.
  (`--init` removes it going forward; commits from before the split still contain it in `main`'s history.)
- **Your branch** (for example `alex`) is `main` plus your memory. It is the branch you work on.
- **`bin/branch-sync`** keeps them in step. After each commit on your branch (git config hooks for
  `post-commit`, `post-merge` and `post-rewrite`, installed by `--install-hook`), it copies the commit to
  `main` with the personal paths left out, and marks it `Synced-From: <sha>` so nothing is copied twice.
  A merge on your branch is copied as what it brought in. Commits made on `main` elsewhere merge back into
  your branch on the next `bin/branch-sync`.

```bash
bin/branch-sync --status        # pending copies, conflicts, whether auto-copy is on
bin/branch-sync                 # copy now, merge outside main commits back
bin/branch-sync --push          # and push both branches (never forced)
bin/branch-sync --continue | --skip | --abort   # after a conflict; brief warns until it is resolved
```

It never rewrites history, never forces a push and never fails your commit. If you amend or rebase after a
copy, it copies the net difference as one commit (never twice). If `main` was last updated from another
machine whose commits you have not pulled, it stops and asks you to pull first; `--mark <sha>` overrides.
`.personal-paths` reads like `.gitignore`. Rules of thumb: edit personal paths only on your branch; keep personal details out of shared files
(`private_terms` in your config makes the test suite enforce it); a commit's message is copied as written,
so it is checked too (next section).

### Publishing `main`

`main` can be a public repository while your branch stays private. Give `main` its own remote, and
`bin/branch-sync --push` sends each branch to its own (`branch.<name>.remote`):

```bash
git remote add public <url of the public repo>
git remote add private <url of your private repo>  # if you cloned the public repo, origin IS public
git config branch.main.remote public
git config branch.<your-branch>.remote private     # --push never guesses this one
bin/publish-check --install-hook --remote public
```

Two checks keep private text off it. Both use your config's `private_terms` plus `publish_terms` (people,
internal document ids: anything your private memory may name but the public tool must not), this
machine's home path and the shapes of common secrets:

- **At copy time**, `branch-sync` does not copy a commit to `main` if its generic half (added lines, file
  names, binary files read as text), its message or its author adds such text. It says why, `--status`
  and every session's briefing show it as BLOCKED, and nothing after it is copied until you amend the
  commit (or `git rebase -i` older ones); the cleaned one is then copied.
- **At push time**, a `pre-push` hook scans everything new for the public repository (by remote name or
  url), lets only `main` through (no tags, no deletions, no other branch), and refuses outright when no
  vocabulary is configured. `publish-check --range public/main..main` runs the same scan by hand.

The gate lives in each checkout's git config, so install it in every checkout that can push there; it
cannot stop `git push --no-verify`. `branch-sync --push` refuses to send your branch to the public repo.

History counts: if `main` ever carried memory or work details, rewrite it in a fresh clone before the
first public push (`git filter-repo --invert-paths --path activity/ ...`, `--replace-text`, `--mailmap`),
then check it with `publish-check --range main --all`.

## Workflows

Pick one before researching or editing; the router suggests one when your prompt clearly asks for it
(a PR link plus "review", "fix APP-123", "start a project ..."), and otherwise stays silent.

| Build | Review and plan | Maintenance |
|---|---|---|
| `investigate` (questions, no edits) · `spec` (design) · `implement` (test + judge loops) · `implement-fast` (one check, low risk) · `gated` (hand-off to `loop/`) | `judge` · `pr-review` (never posts) · `project-plan` · `retro` | `clean-workspace` · `sync-repos` · `context-diet` · `eval-tool` · `compact` |

```bash
wf list                                   # all 14, with when to use each
wf tier --files <paths>                   # suggested assurance tier T0-T3
wf past implement --tier T2 --like "..."  # past runs and how long they took; you judge the range
wf start implement --tier T2 --task "..." --estimate "20-45m" ;  wf next ;  wf pass --evidence ... ;  wf iterate
```

Loops are counted, never timed; hitting a loop budget means escalate, not raise it. Gates need evidence.
Run state is per agent session (Claude Code's or Pi's session id), so parallel sessions each keep their
own run. Full detail: [docs/WORKFLOWS.md](docs/WORKFLOWS.md).

As of 2026-11-04, implementation workflows have a [pre-build review gate](docs/IMPLEMENTATION-GATE.md):
Pi shows the plan, top risks, estimate and a 15-second countdown. Approve immediately, give feedback,
or wait indefinitely. Only untouched ordinary plans auto-start; high-risk plans and non-Pi clients
require explicit approval. This never replaces publishing, destructive-action or production approvals.

As of 2026-11-05, T2/T3 implementations also have a [final verification gate](docs/FINAL-VERIFICATION.md)
after review fixes: run syntax/format/lint/type/test checks and reconcile the final diff with team rules,
personal preferences and recorded learnings. Code or rule-file changes invalidate the evidence on later
workflow advances. T0/T1 and existing frozen runs are unchanged; explicit exceptions remain visible.

## Commands

```bash
brief                     # the whole harness on one screen
activity catchup          # what happened, why, what was learned (14 days)   search <q> | log | learn | pref
context-pack --stats      # what the pack carries, per section
branch-sync --status      # main vs your branch
publish-check --range A..B  # private text in commits before they go public    --install-hook --remote R
wt <branch>               # isolated worktree, reusing an idle slot           wt status | wt clean
git-summary ~/ws          # every repo: branch, dirty, ahead/behind
tokens                    # where the tokens went
agent-doctor              # will this extension or hook conflict with something?
plan-render PLAN.md       # annotatable HTML plan (offline)
whiteboard                # shared review whiteboard (if configured)
agent-notifs              # which agents finished while you were away
```

Few fields by default, `--full` for everything, `--json` for machines, a `next:` hint at the end.
**A non-zero exit means "needs attention", not "crashed"**: capture output before testing it.

## Skills and review agents

Skills (`claude/skills/`) fire on their own: `workflows`, `activity`, `standup`, `plan-review`,
`review-pipeline`, `workspace-tools`, `benchmark`, `learnings`. Review subagents (`claude/agents/`):
`review-happy-path`, `review-edge-cases`, `review-chaos` (pass 1 runs all three in parallel),
`review-judge`, `review-verifier`. The gated engine brings its own (`loop/.claude/agents/`).
`review-process` audits the run itself at T3 (implement and gated): it checks the `wf audit` packet
against reality (reruns the tests, checks evidence, timing and scope). Pi copies live in `pi/agents/`
(written by `bin/pi-agents`: Pi tool names, no extension tools, same prompt); `install.sh` links both
sets.

## Tests

```bash
tests/run_tests.sh               # mechanical checks; tests/run_tests.sh <group> runs one group
tests/eval/eval.sh               # agent-behaviour probes (context, compression, state, catch-up)
(cd loop && python3 tests/test_harness.py)   # the gated engine
```

The suite is deterministic and runs in throwaway directories and a throwaway `HOME` where it installs
anything. It found real defects, including one that mattered: a run-state rebuild that never persisted,
behind 123 passing tests. **Assert the property, not the observable.**

## Not included, on purpose

No compressors, no memory plugins, no giant skill bundles: skill descriptions and hooks are resident in
every session, and `agent-doctor` measures what they cost. Survey and per-tool verdicts:
[research/AGENTIC-WORKFLOW-SETUP.md](research/AGENTIC-WORKFLOW-SETUP.md).

## License

MIT, see [LICENSE](LICENSE).
