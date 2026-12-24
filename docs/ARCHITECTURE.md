# Architecture

Detailed reference for `agentic-workflow`: every component, how the pieces connect, and the
workflows the repo actually handles. For the 2-minute version, read the [README](../README.md).

26 files, ~4,000 lines. Python stdlib and bash only — no runtime dependencies, verified on
Python 3.7.16 and 3.12.14 and on bash 4.2.

---

## 1. The idea the whole repo is built around

Attention is the scarce resource, not compute. So invest it at the **two ends** of a task —
deciding what to build, and deciding whether what got built is good enough — and let mechanism
cover the middle. Everything here is plumbing for that, and splits into three kinds of thing:

| Kind | Enforced by | Examples |
|---|---|---|
| **Mechanism** | code that runs whether or not the model cooperates | hooks, `wt` claims, exit codes, the guard |
| **Judgment** | skills, loaded on demand | `review-pipeline`, `plan-review`, `benchmark` |
| **Standing context** | one small always-loaded file | `claude/AGENTS.md` |

The dividing rule: **anything that must be true is mechanism; anything that requires taste is
judgment.** A read-only reviewer is enforced by a tool allowlist, not by asking the model not to
edit. A prod guard is a hook, not an instruction.

### The cost model that drives every design call

Skill *descriptions* are resident in every session; skill *bodies* load only when the model judges
them relevant. Measured on this install: 87 skills = **6,615 resident tokens** vs **~299,000
deferred** — a 45:1 ratio. That single asymmetry decides most choices here:

- global memory file stays under ~35 lines (33 today)
- conditional knowledge goes in a skill body, never in the global file
- a 286-skill bundle costs ~15 k resident tokens per session and is therefore rejected
- `agent-doctor` measures this so the budget is a number, not a feeling

---

## 2. Two layers: this repo and `agent-loop`

```
┌─ agentic-workflow ─────────────────── the everyday layer ────────────────────┐
│  Always on, every project, zero ceremony.                                    │
│                                                                              │
│  environment       wezterm (laptop) · tmux+resurrect · nvim · starship · fzf  │
│  standing context  ~/.claude/AGENTS.md  (33 lines, loads every session)       │
│  planning          plan-review  →  lavish (or plan-render)  →  annotated HTML │
│  awareness         standup · git-summary · wt status                          │
│  parallelism       wt   (worktree pool, PID-claimed, self-releasing)          │
│  measurement       tokens · agent-doctor                                      │
│  learning          learnings · benchmark                                      │
│  light validation  review-pipeline (light tier)                               │
└──────────────────────────────────┬───────────────────────────────────────────┘
                                   │ review-pipeline routes UP when the change is
                                   │ substantial, gated, or must run unattended
                                   ▼
┌─ agent-loop ───────────────────────── the gated engine ──────────────────────┐
│  Per-project, opted into as .harness/. Hours-long, human-gated, durable.     │
│                                                                              │
│  state    bin/harness + runs/<id>/{spec,plan,status.jsonl,result,review}     │
│  phases   classify → trace_locate → draft → sandbox_deploy → sandbox_test →  │
│           [review] → [dq] → [science] → await_human → ship → done            │
│  gates    typed verdicts {PASS | FAIL:fixable | FAIL:escalate, evidence[]}   │
│  isolation read-only reviewer subagent (tool allowlist, not instruction)     │
│  rails    PreToolUse guard · Stop-hook loop engine · pre-ship gate           │
│  adapt    profiles/*.json — never edit guard code; no profile = fail safe    │
└──────────────────────────────────────────────────────────────────────────────┘
```

**Why two layers and not one.** A skill cannot survive context compaction; only on-disk state can.
A human approval gate has to be deterministic or it is decoration. Conversely, a state machine for
a one-line fix is pure friction. So: durable/gated work is `agent-loop`, everything daily is here.

> The first draft of `review-pipeline` re-implemented `agent-loop`'s stages inline — the exact
> duplicate-category mistake `agent-doctor` warns about. It routes now. Recorded so the boundary
> stays deliberate.

### Ownership table

| Concern | Owner | Why not the other layer |
|---|---|---|
| Multi-hour run state | agent-loop | only disk survives compaction |
| Human approval gate | agent-loop | needs a hook, not a prompt |
| Prod safety | agent-loop | a guard is mechanism |
| Terminal / editor / prompt | agentic-workflow | nothing to gate |
| Worktree lifecycle | agentic-workflow (`wt`) | agent-loop consumes it; one copy only |
| Token & cost accounting | agentic-workflow (`tokens`) | cross-project by nature |
| Conflict auditing | agentic-workflow (`agent-doctor`) | audits agent-loop's hooks too |
| Plan review surface | agentic-workflow (`lavish`, fallback `plan-render`) | happens before a run exists |
| Small-change check | agentic-workflow (light tier) | ceremony would exceed the change |

---

## 3. Repository map

```
agentic-workflow/
├── install.sh                  251  idempotent, reversible installer
├── README.md                   137  the TLDR
├── bin/                             the CLIs (symlinked to ~/.local/bin)
│   ├── wt                      203  git worktree pool
│   ├── git-summary             114  multi-repo status
│   ├── tokens                  326  transcript token/cost accounting
│   ├── agent-doctor            570  extension conflict + budget audit
│   ├── plan-render             417  markdown plan → annotatable HTML
│   └── agent-notifs            187  agents that finished while you were away
├── claude/
│   ├── AGENTS.md                33  standing context (→ ~/.claude/AGENTS.md)
│   ├── hooks/                       agent lifecycle hooks (→ ~/.claude/hooks/*)
│   │   └── agent-notify.sh     183  completion → pending notice + popup
│   └── skills/                      6 skills (→ ~/.claude/skills/*)
│       ├── standup              49  morning catch-up
│       ├── plan-review          66  render a plan for annotation
│       ├── review-pipeline     126  validate work; routes to agent-loop
│       ├── workspace-tools      75  CLI reference for the four tools
│       ├── benchmark            59  A/B comparison method
│       └── learnings            69  knowledge-gap ledger
├── config/
│   ├── wezterm.lua             104  LAPTOP terminal emulator (not the dev host)
│   ├── tmux.conf.append         48  resurrect/continuum + agent visibility
│   ├── nvim/init.lua           144  zero-plugin editor; plugins opt-in
│   ├── starship.toml           103  two-line prompt: repo, branch, dirty state
│   └── pricing.json             12  editable model prices for `tokens`
├── docs/ARCHITECTURE.md             this file
├── docs/HOST-SETUP.md               runbook: the manual steps + host traps behind
│                                    notifications and shell autocomplete
└── tests/
    ├── run_tests.sh            344  95 mechanical checks
    └── eval/
        ├── eval.sh             275  9 measured probes (P1-P6)
        ├── CASES.md            218  8 judgment cases + rubrics
        ├── BASELINE.md         114  recorded runs and findings
        └── BASELINE-*.json          machine-readable probe scores
```

---

## 4. Components in detail

### 4.1 `bin/wt` — worktree pool

**Problem:** every stale worktree is debt. You forget which is which, whether an agent is live in
it, and to remove it.

**Mechanism:** pool at `$WT_POOL_ROOT/<repo>/slot-N` (default `~/.worktrees`). Each slot holds a
`.wt-claim` file containing `pid=`, `since=`, `label=`. Liveness is `kill -0 <pid>` — so **when the
shell that claimed a slot exits, the slot becomes idle by itself.** No daemon, no cleanup cron.

| Command | Behavior |
|---|---|
| `wt [branch]` | reuse an idle slot if one exists, else create one (up to `WT_MAX_SLOTS`, default 8). Prints the path. |
| `wt status` | every slot: in-use / idle, branch, claim label |
| `wt release [path]` | drop the claim |
| `wt clean [--force]` | remove idle slots; refuses dirty or live ones without `--force` |

Non-obvious details, each the fix for a real bug:
- Branch names are validated with `git check-ref-format` **before** touching git, so a typo gets a
  clean message instead of raw git output.
- `.wt-claim` is excluded via the **common** git dir, because a worktree's `.git` is a *file*, not
  a directory, and git reads `info/exclude` from the common dir.
- No bare `"${arr[@]}"` anywhere: bash 4.2 treats an empty array as unset under `set -u`.
- It prints a path and cannot change your shell's cwd — use `cd "$(wt x)"` or the installed
  `wtcd` function.

Exit codes: `0` ok · `1` bad input · `2` not a git repo · `3` pool exhausted.

### 4.2 `bin/git-summary` — multi-repo status

One pass over every repo under a path (default depth 4, so nested `workspace/src/Package` layouts
work). Columns: branch, flag string, staged/modified/untracked, ahead/behind, commit age, subject.

Flags: `S`taged `M`odified `U`ntracked s`T`ashed `^`ahead `v`behind `-`no-upstream.

**The semantic that matters:** exit 1 means *work that could be lost or is not yet shared*.
A missing upstream is reported (`-`) but does **not** raise the exit code — it is normal for a
local-only repo, and conflating the two made clean repos look dirty.

### 4.3 `bin/tokens` — where the tokens went

Reads `~/.claude/projects/<sanitized>/**/*.jsonl` locally; nothing leaves the machine. Honors
`CLAUDE_CONFIG_DIR` / `CLAUDE_CONFIG_DIRS`. Dedupes on the API message id, falling back to the
record uuid. Skips synthetic (`<...>`) models.

Groups by `project | model | day | session | branch`. Reports input, output, cache-write,
cache-read, turns, and an estimated cost.

Two deliberate honesty properties:
- **Unpriced models are counted but excluded from cost, and named.** The estimate is *partial* by
  design rather than silently wrong. Prices live in `config/pricing.json` for you to correct.
- **Cache-read share is always printed.** On this install cache reads are **90.6% of billed
  tokens** and are far cheaper than fresh input — so a large token number does not imply a large
  bill. Any compressor decision should start from this ratio.

Exit: `0` ok · `1` bad usage · `2` no transcripts · `3` no rows in window.

### 4.4 `bin/agent-doctor` — conflict and budget audit

The tool that answers "will installing this break something?" with measurements.

| Check | What it catches |
|---|---|
| hook collisions | 2+ **decision-emitting** hooks on a control-flow event (`Stop`, `PreToolUse`, `SubagentStop`, `PreCompact`). Passive notifiers are correctly treated as additive. |
| guard bypass | a command *rewriter* under a security *guard* on `PreToolUse` — the guard stops seeing the text that runs |
| verb anchoring | a prod matcher with no mutating verb, which would also block prod **reads** |
| fail-closed hooks | a hook that can raise on its own parse error and brick every session |
| context tax | resident vs deferred skill tokens, with real YAML frontmatter parsing |
| memory size | `CLAUDE.md` / `AGENTS.md` length |
| single-slot keys | `statusLine`, `outputStyle`, `model` set in more than one file |
| duplicate category | two code graphs, two memory layers, stacked compressors |
| runtimes | node / python too old for common agent tooling |

Exit: `0` clean · `1` warnings · `2` hard conflicts · `3` unreadable config.

Three correctness properties learned the hard way, all now unit-tested:
1. Descriptions are parsed as **YAML**, including `|` and `>` block scalars — measuring only the
   `description:` line undercounts those ~10x.
2. Skill discovery uses `followlinks=True` with realpath dedupe, because this repo **symlinks**
   skills and `os.walk` skips symlinks by default.
3. A hook only *conflicts* if it emits a decision. Flagging a passive notifier is a false positive,
   and false positives train people to ignore the tool.

### 4.5 `bin/plan-render` — annotatable plan artifact (offline fallback)

**`lavish` is the default plan-review surface; this is the fallback.** `lavish` closes the loop
(`lavish-axi poll` delivers annotations straight back to the agent), pins selected *text* as well
as blocks, auto-detects layout problems, and matches the target project's design system.
`plan-render` wins only on blast radius: no node, no network, no server, no `share` subcommand, and
one committable file. See the `plan-review` skill for the routing rule.

Markdown in, one self-contained HTML file out. Zero dependencies, zero network, nothing uploaded;
annotations persist in `localStorage` keyed by the file's absolute path.

Addressable elements get a comment pin: `##`/`###` headings, unchecked `- [ ]` items, and the block
markers `> DECISION:`, `> OPTION X:`, `> RISK:`, `> ASSUMPTION:`. The sidebar collects comments and
**Copy feedback for agent** puts structured markdown on the clipboard to paste back.

Verified: raw HTML in the source is escaped (no script injection), output has zero external
`src`/`href` refs, and it is byte-identical on Python 3.7 and 3.12.

### 4.6 `claude/hooks/agent-notify.sh` + `bin/agent-notifs` — completion notices

One problem, two halves: with many agents running in parallel herdr panes, a finished agent is
invisible until you happen to look at its pane.

**The hook** (`claude/hooks/agent-notify.sh`, kind as `$1`) fires on four events and records to
`~/.claude/notifications/` (override `CLAUDE_NOTIF_DIR`): `history.jsonl` append-only, plus
`pending/<session_id>.json`. It then pops a toast via `herdr notification show`, `tmux
display-message`, or the terminal bell, whichever is available.

**The ack is the design.** `UserPromptSubmit` deletes that session's pending file, so a notice
survives until you come back and *type at that agent* — not until a popup times out. No daemon
and no polling: the acknowledgement signal is a hook that already fires. Wire all five:

```json
"Stop":             [{"hooks":[{"type":"command","command":"bash '~/.claude/hooks/agent-notify.sh' done"}]}],
"SubagentStop":     [{"hooks":[{"type":"command","command":"bash '~/.claude/hooks/agent-notify.sh' subagent"}]}],
"TaskCompleted":    [{"hooks":[{"type":"command","command":"bash '~/.claude/hooks/agent-notify.sh' task"}]}],
"Notification":     [{"hooks":[{"type":"command","command":"bash '~/.claude/hooks/agent-notify.sh' attention"}]}],
"UserPromptSubmit": [{"hooks":[{"type":"command","command":"bash '~/.claude/hooks/agent-notify.sh' ack"}]}]
```

`install.sh` symlinks the hook but deliberately does **not** write these entries — settings.json
holds credentials and model config, and clobbering it is not worth the convenience. The installer
warns when the hook is linked but unreferenced, because a linked-but-unwired hook is inert.

Two things learned the hard way here:

1. **Record what delivery did, not that it was attempted.** v1 logged before the focus gate and
   before delivery, so a full log looked like proof while nothing had reached a screen. Every
   record now carries `delivery` (`["herdr"]`, `["suppressed:pane-focused"]`, `["none"]`), which is
   what `agent-notifs --undelivered` reads. A test asserts the field is always present.
2. **Popups are gated on focus; the pending record never is.** Suppressing the record for a
   focused pane would drop exactly the completions that land as you look away.

Runs synchronously at 55 ms, not `async` — a notification cut off at turn end is worse than the
latency.

Delivery on this host is its own trap: `delivery = "system"` silently no-ops because the herdr
client runs on the headless dev box, and `{"shown":true}` is not evidence anyone saw it.
That, the two-stage herdr reload, the iTerm2 Alerts toggle, and the shell-history dependency
behind inline autosuggestions are all in [HOST-SETUP.md](HOST-SETUP.md) — the runbook for
configuring this environment from scratch.

### 4.7 Skills

Six, ~983 resident tokens total. Each is judgment, loaded on demand.

| Skill | Fires on | Core rule it enforces |
|---|---|---|
| `standup` | "catch me up", session start | distinguish stale from in-flight; never commit during a standup |
| `plan-review` | presenting a plan or options | every DECISION needs ≥2 real OPTIONs with tradeoffs; recommend a default |
| `review-pipeline` | a change needs checking | pick a tier and say which; adversarial review in a **fresh** context; reviewer cannot fix |
| `workspace-tools` | before hand-rolling worktrees/loops | read cache-read share before believing a token number |
| `benchmark` | "which is faster/cheaper" | define the correctness oracle *before* measuring speed; show the losses |
| `learnings` | "I don't know X", "quiz me" | never inflate confidence; record the misconception, not a tutorial |

### 4.8 `claude/AGENTS.md` — standing context

33 lines, symlinked to `~/.claude/AGENTS.md`, with `~/.claude/CLAUDE.md → AGENTS.md` so one file
serves both conventions. Contains only mechanism-level defaults: don't overweight estimated build
cost; reproduce before fixing; verify don't assert; read before editing; smallest change that works
(never cutting security or a11y); and agent-ergonomic CLI design.

**It grows by correction, not authoring.** When an agent gets something wrong, correct it and tell
it to record the lesson. Conditional knowledge goes to a skill; project detail to the project's own
`AGENTS.md`.

*(2026-11-04)* The file is generic: identical on `main` and on every user's branch. The ingrained
learnings and stated preferences that `activity ingrain` used to write into a marker block here now go to
`activity/global/INGRAINED.md` (personal memory, see 4.10), which the context pack loads right after this
file. A test fails if the marker block comes back.

### 4.8b `bin/context-pack`: forced startup context in every agent (2026-11-03)

**Problem:** the vault's "Start here" steps were instructions. Pi ran none of the Claude Code
SessionStart hooks, and neither agent loaded the work files (`Work/AGENTS.md`, `NOW.md`, `TODO.md`),
so a session could answer a work question without the work context. The user asked for full harness,
workflow and work context in every session, before any answer.

**Mechanism:** `bin/context-pack` builds one document from the files: the brief, `claude/AGENTS.md`,
global preferences and learnings, every workflow (description, when, phases), recent harness and work
activity (newest first), work rules, `NOW.md`, open `TODO.md` items (Done omitted), the project index,
and, when the session starts in another repo, that repo's rules and worktree command. Rule 1 inside it:
before a work answer, read the topic's home file; the pack is a snapshot and the files win. Measured
2026-11-03: ~72 KB, ~18K tokens. *(Superseded 2026-11-04 by the diet below: ~47 KB, ~12K tokens.)*

| Agent | Wiring | Notes |
|---|---|---|
| Pi | `pi/harness-context.ts`, loaded by a one-line shim in `~/.pi/agent/extensions/` | whole pack in a `harness_context` system-prompt section, fixed for the session (cache-friendly) *(superseded 2026-11-04: one section per pack section, rebuilt when a source changes; see below)*; `wf-route` runs on every prompt; `/context-pack [refresh]`; `HARNESS_CONTEXT=0` opts out |
| Claude Code | 14 `claude/hooks/context-pack.sh N 14` SessionStart hooks + `workflow-router.sh` on UserPromptSubmit, in `~/.claude/settings.json` | each hook output is capped at 10,000 UTF-16 units (a longer one becomes a 2 KB preview the model rarely opens), so the pack is split on line boundaries into <=9,200-unit parts; the parallel hooks share one per-session snapshot built under a lock, so the parts always agree; extra hooks print nothing; too few prints an OVERFLOW line, and `run_tests.sh context-pack` fails when today's pack would not fit the registered hooks (9 of 14 used on 2026-11-03) |

The vault's `.claude/settings.json` no longer runs `harness-brief.sh`, `activity-catchup.sh` or the
router itself: the global hooks cover the vault, and running both would inject them twice. A missing
source shows as `[unavailable: ...]`, and a missing pack makes part 1 (or the Pi section) tell the agent
to say so: unlike the other startup hooks, this one is loud when broken. Tests: `run_tests.sh
context-pack` (every part under the cap, parts rebuild the pack exactly, overflow, missing sources);
end-to-end on the real request: `tests/pi-harness-context-probe.ts`.

*(2026-11-04)* A workspace that never set up a work context (no `activity_root` in `harness.config.json`
and no `workcontext/` folder; a fresh clone) gets one quiet "Work context: none configured" section
instead of five `[unavailable]` alarms. A configured `activity_root` whose files are missing still
alarms. Missing personal memory (no preferences, learnings or log yet, as on the generic `main`) reads
"none yet", not unavailable.

**2026-11-04: diet and live updates.** The user asked whether all 18K tokens were needed and how new
information reaches a running session. Measured per section, a third was low value, so the pack now
loads short views. The files stay verbatim (never compact); the views are generated layers that name
their file:
- `TODO.md`: each open item's opening plus `>> latest:` its most recently dated note (a heuristic: stamped past dates win; window and target dates are ignored; undated items fall back to the last ` · ` update), links stripped,
  ticked and Done left out, with a header saying to read the file before acting (23.7K -> 9.3K chars).
- Learnings: titles only.
- Workflows: name, purpose and when; phases come from `wf show`/`wf next`.
- Activity: one line per entry, without the why (harness 5, work 12).
- Brief: its 'Latest activity' lines are dropped.

Result: 73.8K -> 47.4K chars (6 hook parts). A test fails when the live pack passes 56,000 bytes.

Updates: `context-pack --json` returns the sections and a watch map (source file or directory ->
sections; activity logs are not watched, because the agent appends to them all session).

| Agent | How a mid-session edit arrives |
|---|---|
| Pi | every run stats the watched files; if one is newer than the build, it rebuilds, and Pi sends only the sections whose text changed (a transcript delta). A failed rebuild keeps the last good pack and warns |
| Claude Code | a UserPromptSubmit hook `context-pack.sh changed` runs `context-pack --changed <session_id>`: it compares watched mtimes with the session's snapshot and adds a one-time `[context-pack] changed ...` note naming the files to re-read (state: `sessions/<sid>.seen.json`) |

End-to-end checks (manual, they need the network): `tests/pi-context-refresh-e2e.py` (Pi over RPC: edit
`NOW.md` between two turns, and the second answer has the new value) and
`tests/claude-context-changed-e2e.py` (`claude -p` stream-json: the second turn quotes the note).

### 4.9 `install.sh`

| Property | How |
|---|---|
| reversible | `--uninstall` removes symlinks and marker blocks |
| non-destructive | real files in the way are copied to `*.pre-agentic-workflow` |
| idempotent | marker-delimited blocks are *replaced*, never appended twice (asserted by the suite) |
| inspectable | `--dry-run` prints every action |
| partial | `--only memory,tmux,nvim,shell,starship,claude,pi,bin,activity` |
| live | config is **symlinked**, so `git pull` updates your setup |
| wires agents *(2026-11-04)* | `install/wire.py` edits Claude Code's `settings.json` in place: parsed (invalid JSON refused untouched), backed up once, every earlier harness hook entry (any path, including the replaced `harness-brief.sh`/`activity-catchup.sh`) swapped for the 14 context-pack parts + router + change notice, written atomically; a second run is byte-identical. For Pi it writes a one-line extension shim pointing at this clone. `--uninstall` removes only those entries. All of it is tested in a throwaway `HOME` |

Shell additions are split: PATH and env vars unconditionally, prompt/completions/keybindings only
when `[[ -o interactive && -t 0 ]]` — because `zle` and `compdef` do not exist in `zsh -c`.

---

### 4.10 `bin/branch-sync`: generic `main`, personal branch (2026-11-04)

**Problem:** the repo held two things: the harness, and one user's memory of using it (the activity log,
learnings, preferences, the generated `ACTIVITY.md` views). Anyone who cloned it got that user's history
and preferences as their own standing context.

**Mechanism:** `.personal-paths` lists the memory (git glob pathspecs). `main` ships without it; a user's
own branch is `main` plus their memory, and is where they work. `bin/branch-sync` copies each new commit
on the personal branch to `main` with those paths excluded (`git diff-tree` limited by exclude
pathspecs, `git apply --3way` in a private worktree under the repo's git dir, committed with the
original author and message plus a `Synced-From: <sha>` trailer, then a compare-and-swap `update-ref`).
The trailer is the record of what was copied, so nothing is copied twice. Commits made on `main` from
elsewhere (no trailer) merge back into the personal branch; ones that touch personal paths are refused.

| Case | Behaviour |
|---|---|
| set-up | `--init` on the personal branch commits "main minus personal paths" onto main, then `git merge -s ours` so that removal is recorded as merged and can never flow back; a fresh clone of a clean main needs no commit (`branchsync.start` in git config instead) |
| automatic | git config hooks (`hook.branch-sync.event` = `post-commit`, `post-merge` for `git merge`/`git pull`, `post-rewrite` for amend/rebase) run the copy on the personal branch; silent elsewhere and during a rebase, and branch-sync's own commits carry `BRANCH_SYNC_ACTIVE` so they never re-trigger it. Git's hook-only variables (`GIT_INDEX_FILE`, ...) are dropped for the private worktree's git calls; `MERGE_HEAD` still on disk during `post-merge` is recognised as a finished merge |
| merges | a merge on the personal branch is copied as its diff against its first parent (what it brought in); a merge whose other parents are all on main (main merged back in) is skipped |
| patterns | `.personal-paths` lines read like `.gitignore` (slash-less patterns match at any depth; a folder's contents match), expanded to git glob pathspecs; `!` is refused |
| conflict | recorded in `<git dir>/branch-sync/CONFLICT`; the commit itself still succeeds; `brief` (so every session's pack) warns until `--continue`, `--skip` or `--abort` |
| history rewrite | if the last copied commit is no longer in the personal branch but is in its reflog (a local amend, rebase or reset), the net difference in generic files is copied as one catch-up commit; if it never was a tip here (main updated from another machine, not yet pulled), it stops and asks for a pull, since a catch-up would revert that machine's work; `--mark <sha>` overrides |
| safety | never rewrites history, never forces a push (`--push` is fast-forward only, each branch to its own `branch.<name>.remote`), refuses while `main` is checked out in another worktree |
| private text | a commit whose generic half (added lines, file names, binary files as text), message or identity adds private text (bin/publish-check's vocabulary) is not copied; recorded in `<git dir>/branch-sync/BLOCKED`, shown by `--status` and `brief`, cleared once the amended commit is copied (2026-11-05) |

Only what is listed in `.personal-paths` stays off main as files; text inside shared files and messages is
checked against the workspace vocabulary (the publishable tests, `private_terms`, and the copy-time check
below). Tests: `run_tests.sh branch-sync`, in a scratch repo.

### 4.11 `bin/publish-check`: a public `main` (2026-11-05)

**Problem:** `main` became a public repository. Every commit on the personal branch reaches it
automatically, so one careless line (a colleague's name, an internal document id, a home path) would be
published with no human in the loop.

**Mechanism:** one scanner, used twice. Vocabulary: the workspace config's `private_terms` and
`publish_terms` (regexes; the config never ships, so neither does the list), this machine's home path,
secret shapes; and `.personal-paths` for files. **Copy time:** `branch-sync` loads `publish-check` and
scans the patch's added lines and the message before applying it. **Push time:** a `pre-push` config
hook (`hook.publish-check.*`) gates pushes to `publish.remote`, matched by name or by url (so a second
remote or a bare url for the same repository is gated too). It scans every outgoing commit
(`git log -p -a -m`: added lines, file names, binary files as text, messages, author and committer, after
folding look-alike and invisible characters), admits only `refs/heads/<publish.branch>`, refuses tags and
deletions, refuses when the vocabulary is empty or the config unreadable, and refuses when the checkout
lacks the script. Diff headers are recognised by position, so an added line starting with `++` is still
content. Other remotes are untouched; `branch-sync --push` needs the personal branch's remote set
explicitly and refuses the public one. Tests: `run_tests.sh publish-check`, with bare repos as the
remotes. Not covered: `git push --no-verify`, checkouts where the hook was never installed, text in
encodings other than UTF-8 (UTF-16), and private facts phrased without any listed term, which is why the
first publication also had a read-through review.

## 5. Workflows this repo handles

### W1 — Morning startup
`herdr` attach restores the layout → `/standup` runs `git-summary`, `wt status`, `tokens --days 3`,
`agent-doctor --quiet`, then reads the memory dir for in-flight work → reports what needs a
decision, what is in flight, what is quiet, and housekeeping. Read-only by contract.

### W2 — Plan a change
Voice or typed prompt → agent writes `PLAN.md` with `DECISION`/`OPTION`/`RISK`/`ASSUMPTION` blocks
→ `plan-render PLAN.md` → you annotate specific elements in the browser → **Copy feedback for
agent** → agent addresses each numbered comment, saying what it changed and what it rejected and
why → re-render until no open decisions → **then build, with no further input needed.**

### W3 — Execute one change
`cd "$(wt feature-x)"` for an isolated worktree → implement → `review-pipeline` light tier →
evidence doc at `.review/<ts>/EVIDENCE.md` → stop before push.

### W4 — Execute several changes in parallel
One tmux/herdr pane per task, each `wtcd <branch>` into its own slot. `wt status` shows which are
live. Closing a pane frees its slot; the next `wt` reuses it. `wt clean` reclaims idle ones.

### W5 — Gated / unattended change
`review-pipeline` routes to `agent-loop`: `harness init --spec` → the `harness-run` skill drives
classify → … → gates → `await_human` → you run `harness approve` → `ship`. The Stop hook keeps it
going for hours; state on disk means it resumes after compaction (`harness rebuild`).

### W6 — Overnight bounded run
`gnhf --stop-when "<condition>" --max-tokens N --worktree` against a verifiable objective
(cut page load time, grow e2e coverage). Hard stop conditions are the point — no waking up to a
burnt quota.

### W7 — Decide whether to adopt a tool
`agent-doctor` before → install one thing → `agent-doctor` after. If the verdict changed, the
thing you just installed caused it. Then `benchmark`: ≥5 real tasks, ≥3 runs, correctness oracle
defined first, report the losing rows too. Adopt on your own numbers, never on a star count.

### W8 — Understand where the budget goes
`tokens --by model|day|session` → read the cache-read share first → `agent-doctor` for the resident
tax → only then consider a compressor, and only one, closest to the source.

### W9 — Capture and resurface a knowledge gap
Saying "I don't know X" triggers `learnings`: record why it came up, the specific misconception,
and the resolution — not a tutorial. On recurrence, start from the recorded misconception. "Quiz
me" ranks by encounters desc, confidence asc.

### W10 — Verify the harness itself
`tests/run_tests.sh` (95 mechanical) + `tests/eval/eval.sh` (9 probes) + the C-cases in
`tests/eval/CASES.md`, recorded in `BASELINE.md`. Run this whenever you change a hook, a skill, or
the global memory file.

---

## 6. Testing architecture

Three tiers, deliberately separated by how comparable they are.

| Tier | File | Count | Comparable? |
|---|---|---|---|
| Mechanical regression | `tests/run_tests.sh` | 95 checks | exactly |
| Measured probes | `tests/eval/eval.sh` | 9 probes (P1-P6) | exactly, fixed seed |
| Judgment cases | `tests/eval/CASES.md` | 8 cases, 78 points | yes, if prompts stay verbatim |

Probes: **P1** needle recovery from a 42 KB corpus · **P2** critical-line survival (prescribed grep
keeps 3/3 at 99.9% reduction; `tail -20` keeps 0/3) · **P3** run state survives simulated
compaction · **P4** resident context budget · **P5** token accounting internal consistency ·
**P6** output discipline.

**The rule that makes this worth running:** *assert the property, not the observable.* `agent-loop`
had 123 passing tests over a broken resume path because the rebuild test checked the printed
output instead of whether the run was still usable. See `BASELINE.md` for all seven defects the
suites found and the two transferable lessons.

---

## 7. Invariants

1. Zero runtime dependencies; works on Python 3.7 and 3.12, bash 4.2.
2. Every CLI is agent-ergonomic: few fields by default, `--full`, `--json`, pre-computed
   aggregates, explicit empty-set message, structured exit codes, `next:` hint.
3. Exit codes carry findings. **Consequence:** capture output before testing it — `cmd || fallback`
   and `set -o pipefail` will misread a finding as a failure. This cost two false regressions.
4. Prefer a thin CLI over an MCP server; MCP schema overhead is charged every turn.
5. The always-loaded layer is a tax; the on-demand layer is free.
6. Install is reversible and never overwrites a real file.
7. Nothing is uploaded. Every tool here is local-only.
8. Anything that must be true is mechanism, not instruction.

## 8. Deliberately not included

Third-party agent extensions beyond four audited ones (`humanizer`, `archify`,
`test-driven-development`, `security-and-hardening`, `debugging-and-error-recovery`,
`source-driven-development`, `lavish`, plus `gnhf` and the `skills` CLI). Declined: `treehouse` /
`codeburn` (duplicate `wt` / `tokens`), `claude-mem` (`Stop` collision, hosted key,
crypto token in README), compressors (`caveman` / `rtk` / `headroom` — no baseline justifies them
at 90% cache reads), `ECC` (~15 k resident tokens). Full survey and per-tool verdicts:
[`../research/AGENTIC-WORKFLOW-SETUP.md`](../research/AGENTIC-WORKFLOW-SETUP.md).
