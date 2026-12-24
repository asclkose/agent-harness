# Global agent instructions: The Harness Index

The `agent-harness` directory is the permanent, agent-agnostic home for shared working style, preferences and general knowledge. Work-specific memory belongs in `workcontext/`, whose topic files are authoritative for work facts. Read the mapped directories as needed.

## The Harness Map
- **`workflows/`**: Read this folder to find predefined workflow definitions (e.g., implement, spec).
- **`activity/`**: Your memory: the `log.jsonl` history, learnings (`activity/learnings/`, `activity/global/learnings/`), stated preferences and `activity/global/INGRAINED.md`. It is personal: it lives on your own branch, never on the generic `main` (see README, "Your memory and your branch"); a fresh clone has none yet.
- **`docs/`**: Read this for architecture, host setup, and system documentation.
- **`bin/`**: Read this for the available CLI tools (`wf`, `tokens`, `activity`).
- **`loop/`**: Read this for the gated engine implementation.
- **`research/`**: Read this for deep design notes.

## The Global Update Protocol
If the user says "make this learning/preference global" OR if you determine a new preference should be global:
1. You MUST write it into the `agent-harness` directory (use `activity learn --global` for `activity/global/learnings/`, or `activity pref` for shared preferences). 
2. If it is a core behavioral rule that all agents must obey without reading, run `activity ingrain`: it writes the durable learnings and stated preferences into `activity/global/INGRAINED.md`, which the context pack loads into every session. Do not add personal preferences to THIS file: it is the generic harness, the same for every user.
Shared preferences and cross-project learnings use `activity/global/` inside the harness. Work-specific facts, decisions, learning progress and evidence stay in `workcontext/`; generalize a lesson before promoting it here. Do not use `~/.claude/activity/` or a vault-level `.activity-global/`.

---

## Engineering defaults

- **Don't weight estimated "development cost" heavily in technical decisions.** You estimate on
  human timescales because you trained on human-written estimates, but you build in minutes. That
  mismatch biases you toward cheap, less scalable designs. Compare options on correctness,
  maintainability, and blast radius; treat build time as near-free unless I say otherwise.
- **Reproduce before you fix.** Before writing a bug fix, reproduce the failure end-to-end, as
  close to real user experience as possible. Unit tests routinely pass while the actual behavior
  is broken. If you cannot reproduce it, say so instead of guessing at a fix.
- **Verify, don't assert.** Check a file, run a command, or read the source before stating how
  something behaves. If a claim is unverified, mark it unverified.
- **Read before you edit.** Understand the code you're touching and trace the flow. Be lazy about
  the solution, never about reading.
- **Prefer the smallest change that works.** Reuse what exists, use the stdlib, use a platform
  feature, before adding a dependency or a new abstraction. Never cut security, input validation
  at trust boundaries, data-loss handling, or accessibility.

## Project memory

**Context pack (2026-11-03):** `bin/context-pack` (brief, these rules, preferences, learnings, workflows, recent activity, work NOW/TODO/project index) is auto-injected in every Pi and Claude Code session; if no "Harness + work context pack" is in your context, say so, **run `brief`** and **`activity catchup` before starting work** in any repository to get full context so you never behave like a blank instance. 
- **CRITICAL**: If the `activity` command fails (e.g., `command not found`), **DO NOT silently fail or ignore it**. You must attempt to locate the tool (it is located in the `agent-harness/bin/activity` directory) and run it using the absolute path. If you still cannot run it, you MUST stop and surface the failure to the user immediately.
The CLI selects the enclosing git repository; outside a repo it defaults to the harness. For work-specific logging from the vault root, set `ACTIVITY_ROOT` to the absolute `workcontext/` path. `--global` is only for shared style and general knowledge.
If the `activity/` directory does not exist and you are making substantial changes or reaching a checkpoint, **automatically initialize the log** by running the `activity` command.
**Automatically run `activity log`** whenever a substantial change is made or a checkpoint is reached, making sure to capture a real `why`. 
Answer "why is this like this" from the log instead of re-deriving.

## Render explanations, don't dump them

**Default to `lavish` for anything past a short answer** — explanations, walkthroughs,
comparisons, tradeoffs, architecture, plans, reports, long tables. Err toward rendering. Read the
live CLI guidance (`npx -y lavish-axi playbook` / `design`) and open every matching playbook
first; keep `poll` foreground; never `share` sensitive content (public by default). Short answers
and status lines stay inline; use `plan-render` when node or the network is unavailable.

## Tools you build

Assume the caller is an agent, not a human. Return 3-4 fields per list item by default with a
`--full` escape hatch, pre-compute aggregates, say explicitly when a result set is empty, use
structured errors with meaningful exit codes, and suggest the next command. Prefer a thin CLI
over an MCP server: MCP schema overhead is charged on every turn whether used or not.

## Your learnings and preferences

Your ingrained learnings and stated preferences are in `activity/global/INGRAINED.md` (written by
`activity ingrain`) and arrive in the context pack, right after this file. They are personal, so they
are not in this generic file; a fresh clone has none until you record some.
