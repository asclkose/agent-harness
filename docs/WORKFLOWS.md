# Workflows and how this repo learns

Three parts. **Part 0** is the `wf` system: named workflows with count-based loops that you pick
at the start of a task. **Part 1** traces each one at the command level. **Part 2** is the learning
machinery, with 14 traces showing how a mistake becomes a permanent check.

Companion to [`ARCHITECTURE.md`](ARCHITECTURE.md) (what the pieces are) and
[`../README.md`](../README.md) (the 2-minute version).

---

# Part 0 — The `wf` system

Different work has different shapes. Answering a question is not building a feature; building a
feature quickly is not building it carefully. `wf` makes that choice explicit and then holds you
to it.

**Loops are counted, never timed.** "Run the judge 3 times" is a budget you can reason about;
"loop for 10 minutes" is not. Every loop has a `max_iterations` and an `until` condition, and
hitting the budget is treated as a signal — not something to raise so a red gate goes green.

```bash
wf list                                       # what exists
wf show implement                             # phases, loop budgets, gates
wf start implement --task "add a retry cap"
wf next                                       # what to do now — called constantly
wf iterate --note "pass 1: 2 findings"        # one loop pass, same phase
wf pass --note "suite green"                  # phase satisfied -> advance
wf fail --note "cannot reproduce"             # -> escalate to the human, stop
wf status ; wf log                            # where am I / what happened
```

## The fourteen workflows

| Workflow | Loops | Edits code | Use when |
|---|---|---|---|
| `investigate` | `locate` ×4 | no | a question, "how does X work", "why is Y slow", triage |
| `spec` | `recall` ×3, `architect` ×2 | no | "design X", requirements not pinned down |
| `implement` | `test` ×3-5, `judge` ×2 | **yes** | default for real work; correctness matters. Walks the team's pre-review checklist item by item (`team_checklist`, `wf config` → `pr_checklist`), then explains the change on the whiteboard (`bin/whiteboard`) before the PR |
| `implement-fast` | none | **yes** | typo, log line, comment, doc edit, version bump. At T1 ends with a short whiteboard explanation |
| `judge` | `judge` ×2 | no | "review this" for code in this workspace you didn't watch |
| `pr-review` | `review` ×1-2 | no | someone else's PR: whiteboard first (`bin/whiteboard`, skipped when `wf config` has none), background check, worktree, fresh-context review, verified findings, never posts |
| `project-plan` | `recall` ×2, `approach` ×2 | no | "start a project": frame, prior work, options, sized and estimated tickets, human decides |
| `gated` | delegates | **yes** | multi-file, schema/API/infra, sandbox deploy, hours-long |
| `clean-workspace` | `verify` ×2 | no | hygiene: worktrees, logs, state, skills, MCP servers |
| `sync-repos` | `sync` ×3 | no | rebase every repo against its remote |
| `context-diet` | `remeasure` ×3 | no | cut resident cost until it fits a budget |
| `eval-tool` | `measure` ×3 | no | evaluate a tool/skill/architecture against a baseline |
| `retro` | `reproduce` ×2, `ingrain` ×3 | yes | extract what was learned and mechanise it |
| `compact` | `repair` ×2, `promote` ×3 | no | compact the activity log without losing the why |

**Every state-changing workflow carries a mandatory `log` phase**, and `investigate` / `spec` /
`judge` log their findings and decisions. That is how activity tracking stays universal instead of
depending on anyone remembering. `retro` and `compact` are the learning pair: `retro` runs after
work to reproduce, record and **ingrain** lessons up the durability ladder; `compact` runs
periodically to repair thin entries *before* archiving them, promote learnings by recurrence, and
verify catch-up still reads correctly afterward.

The last four are **maintenance and meta** workflows. Three of them are destructive, so
`clean-workspace` carries a `confirm` human gate that nothing is deleted before, and `sync-repos`
aborts any rebase it cannot finish rather than leaving a repo in a broken intermediate state.
`eval-tool` phase 2 is *write the capability comparison table before installing anything* — the
rubric criterion added after an in-repo tool was once preferred over a better third-party one with
no numbers taken.

`spec`'s `recall` loop is the deep-dive: it re-reads memory, `$LEARNINGS_DIR`, docs, project
`AGENTS.md`, prior specs and evidence, and git history for earlier attempts — looping until a pass
finds no new prior art. `implement`'s `judge` loop is LLM-as-judge: a **read-only subagent in a
fresh context** each pass, returning typed findings, with read-only enforced by tool allowlist
rather than instruction.

`implement-fast` carries a `refuse_if` list — auth/credentials/crypto, schema or data-loss,
public API or wire format, concurrency or critical-path error handling, or deleting more than it
adds. Its first phase is a gate that **stops and tells you to use `implement` instead**, so "fast"
cannot quietly become "unverified on something risky."

## Tiers, estimates, evidence and routing

**Every code workflow is sized before it starts.** `config/tiers.json` defines T0 (no behavior change)
through T3 (auth, schema, deploy order, lockfiles). `wf tier --range <base>...HEAD --repo <path>`
suggests one from the diff plus the workspace's risky paths; raising it is free, lowering needs a
stated reason. The tier picks which phases run (`implement` at T1 skips `second_opinion`) and each
loop's budget (`judge` is up to 2 passes at T1, 3 at T2/T3; a clean pass ends it). `implement` refuses T0 and points at
`implement-fast`.

**Every run states its time estimate first, and the agent makes it (2026-11-04).** The user:
"the agent should make the time determination; the workflow or agent harness should just hold
past tasks and how long they took." `wf past [<workflow>] [--tier T] [--like "<task words>"]`
lists finished runs most similar first (words shared with the task, then same tier, then
newest): actual time, the estimate each had (`you` or, before this date, `wf`), inside / over /
under, and the latest note, with the median and spread of actual times and the agent's own track
record (how many of its ranges held; actual time against its high end). It projects nothing. The
agent judges a range from that and the task, tells the user, and passes it: `wf start <wf> --tier
T --estimate "20-45m" --basis "<why>"` (`1-2h`, `45m-1h30m`, an en-dash or `to` also parse; a
single number is refused, since it cannot be scored). In an agent session (Claude Code or Pi
session id set) `wf start` refuses without one and prints the record instead; a human shell may
skip it. `wf status` and `wf next` warn once elapsed time passes the high end and say to stop and
ask past twice it (G-0016). A finished run is scored against the agent's range when read, so
`wf estimate --history` and `wf past` score old and new runs the same way. The phases' `est_min`
values are no longer used. *Superseded 2026-11-04, kept as written:* Each phase carries `est_min` per tier; `wf start`
prints the table and the total, `wf status` shows elapsed vs estimate, and a finished run logs
actual vs estimate. The phases' `est_min` values are a fixed plan on a human timescale, so the
headline estimate is calibrated from the run log (`.wf/log.jsonl`, shared by every session and
never trimmed): the median actual/plan ratio of the newest 20 finished runs, from the narrowest
pool with at least three (this workflow at this tier, then this workflow at any tier, then every
workflow), shown as `~X (likely lo–hi)`. The range is the 10th-90th percentile of those ratios,
never narrower than 0.7x-1.5x the median. Each run records its predicted range; `wf estimate
--history` lists plan, predicted range, actual, whether it landed inside, and the hit rate, and
`wf note "<why>"` attaches an explanation to the current or last run (2026-10-29, the user: "keep a
longer term log ... more realistic estimates; give a range"). `wf park` stops the
clock while a run waits on someone (a review parked until its author answers); `wf resume` or any
pass restarts it, so parked time never counts as work.

**A gate cannot be passed on say-so.** `wf pass` on a gate phase needs `--evidence`: a file or a
real sentence for `any`; the file the phase produced for `file`; a findings JSON for `findings`,
where every finding carries its `claim` and its `evidence`; for `findings-clean` the gate refuses
(exit 4) while any open finding is above `low` (escalated and reasoned dismissals pass); for
`findings-verified` the verifier must keep every reviewed finding (matched by file and claim), set
a verdict on each, replace the evidence of a CONFIRMED one with its own reproduction, give a
`verdict_note` for PLAUSIBLE or REJECTED, and explain any lowered severity. A review loop marked
`on_budget: advance` (pr-review) moves on with its findings when the budget runs out, so they still
get verified and written up as "did not converge". `--override "<who accepted it and why>"`
exists for a human's call and is recorded. Phase text names harness CLIs by absolute path
(`{bin}`), because a vault-scoped install does not put them on PATH.

**Nobody has to type `wf start`.** `claude/hooks/workflow-router.sh` (UserPromptSubmit) reads
each prompt: a PR link + "review" (or "take a look", "thoughts?", "find the bugs") routes to
`pr-review`, a ticket or its link + "fix this" / "make a PR" to `implement`, "start a project" to
`project-plan`, "look into / dig into / investigate" + a ticket (or a ticket link on its own) to
`investigate`, "going forward…" to a capture note. Inside an active run a bare ticket is taken as
an answer, and a new request is told to finish or park the open run first. Housekeeping about a ref (add it to a TODO
list, a note in a status file, remove its worktree) and weaker signals stay silent. The same hook
at SessionStart flags review misses left unswept for over a week.

**Code changes happen in the code repo's own worktrees, from any session.** `implement` and
`implement-fast` start with a gated isolate step: the workspace config's `repos.<name>` names the
repo, its own worktree command and layout (`worktree`, `worktree_path`), and `wf` refuses a path
that is a repo's main checkout, a worktree of an unconfigured repo, or one not laid out the repo's
way. `claude/hooks/repo-hooks.py` forwards the repo's listed Claude Code hooks (`repos.<name>.hooks`,
e.g. format-and-check on every edit) to a workspace session editing there, run from that checkout.

**Review passes: at most 2; the first is three lenses in parallel.** Pass 1 of `implement`/`judge`/`pr-review`
dispatches `review-happy-path`, `review-edge-cases` (both Read, Grep, Glob) and `review-chaos` (adds Bash, never
edits; runs the code with hostile input) in one message, each pinned to Opus 5.5 at medium effort in its
frontmatter. Findings are triaged before any fix: true (the verifier reproduces) and in scope (ticket title and
description) get fixed; true but out of scope go to the follow-up; false are rejected. Pass 2, if needed, is one
fresh `review-judge` (2026-10-28).

**Reviewers are read-only by tool list.** `claude/agents/review-judge.md` (Read, Grep, Glob) finds;
`claude/agents/review-verifier.md` (adds Bash, never edits) reproduces and sets verdicts. The
workflows dispatch them by `subagent_type`; the workspace links them (and the loop's agents and
skills) into its `.claude/`. In Pi (2026-11-04), `pi/agents/` holds copies written by `bin/pi-agents`:
Pi matches tool names exactly (`read, grep, find, ls`), so a Claude Code file would leave a
reviewer with no tools, and Pi subagents inherit extension tools (`codemode` can call others), so
the copies set `extensions: none`; link them into `<workspace>/.pi/agents/`. A findings file lists
the reviewers that ran in a top-level `reviewers` array; wf records them (with each finding's
`found_by`) and warns when a fresh-context phase's file names none. It is a label, not proof.

**What `wf` can and cannot make the agent do (2026-11-04).** `wf` is a referee the agent calls, not a
supervisor: it refuses to *record* a phase without the right evidence, but it cannot stop the agent
from doing later work early, from never starting a run, or from walking away. Three additions narrow
that gap without pretending to close it. (1) While a session has an open run, `wf-route` adds one
line to every prompt naming it (phase, time against the estimate, past 2x: stop and ask), so a run is
not silently dropped; on 2026-11-04 seven runs had sat open for up to nine days. (2) The session-start
pack lists unfinished runs from any session (`wf runs`), with `wf adopt <session>` to take one over;
the agent mentions them and adopts or aborts only with the user's say-so. (3) At T3, implement and
gated end with an `audit` phase: `wf audit` prints the run's record (pass times and gaps, evidence
and whether its file changed since, overrides, refusals, loop use, mechanical flags), and a fresh
read-only `review-process` agent checks it against reality (reruns the tests, reads the diff, compares
pass times with the git log). The agent still dispatches the auditor itself; what changes is that
skipping it, or faking its findings, now has to be done deliberately and leaves a record. The
installer also links every reviewer agent (Claude Code and Pi) now, and `--workspace` keeps the whole
install inside one folder.

**The loop engine's rails are installed workspace-wide but scoped.** `harness init` records the
Claude Code session that owns the run. The PreToolUse guard (`HARNESS_GUARD_SCOPE=active-run`) and
the Stop gate (`HARNESS_STOP_SCOPE=owner`) act only on that session, so other sessions keep
working while a gated run is in flight. The guard evaluates each simple command of a compound
line, tolerates flags before a verb (`kubectl --context X delete`, `git -C dir push`), covers
MCP tools other than known reads, `Monitor` commands, and Write/Edit or shell writes to the run's
own state files. Each simple command is also read without its wrappers and shell keywords (`do`, `then`, `(`, `!`,
`sudo`, `env -u`, `timeout`, `xargs`, `uv run`), and a script handed to `sh -c`, tmux or ssh, a
`$(...)` or backtick substitution, and a heredoc fed to a shell, `bq query`, psql or mysql are
checked as commands too. Unquoted `#` comments are skipped (an apostrophe in one opens no quote),
and run-state paths are resolved against the command's own `cd`. gcloud and bq writes are decided by their command word (and, for `bq
query`, by the SQL with its literals and comments removed); copies by direction, with sandbox
contexts allowed. It fails closed on an unreadable run state or an invalid profile regex, refuses
`harness approve`/`init`/`set-active` from the agent, and treats an approval as revoked by any
later rejection or gate verdict. A new session resumes a run with `harness claim`; the CLI refuses
run-changing commands from a session that does not own the run.

**What the guard is not:** it is a seatbelt for an honest agent making a mistake, not a jail for a
hostile one. Shell indirection (`g=git; $g push`) defeats any pattern matcher. The real fences
are read-only prod credentials and human-only merge and deploy approval, which stay in place
underneath.

Known limits, accepted on purpose (2026-10-24, after three review passes):
- Shell indirection, eval, base64, `python -c` writing files: a pattern matcher cannot follow them.
- `harness finish` (any status) ends the run and its rails; an investigation legitimately
  finishes `done` without shipping, so the CLI allows it.
- MCP tools are judged by name: a read verb in the name passes during a run.
- A nested session (`claude -p` from inside the run) has its own session id and is not guarded.
- Inside the owner session, text that looks like a command (a grep pattern, an echo) is
  sometimes blocked during a run. That is the cost of matching early.

**Workspace wiring** lives outside the harness, in `harness.config.json` next to it (`wf config`):
the review knowledge base, the misses log, the learner profile the `pr-review` background phase
reads, the team's rules, the build map, the loop engine's profile/oracle/reviewer traps, and the
workspace's risky paths and ticket prefixes.

## Composing

```
spec  →  (you decide)  →  implement  →  judge        # the careful path
investigate  →  spec  →  gated                       # unknown territory, big change
implement-fast  →  judge                             # fast, then verified anyway
```

## State survives compaction

State is on disk in `.wf/` (atomic writes, append-only `log.jsonl`). After a compaction, run
`wf next` instead of re-deriving where you were. A stopped run carries its `on_exhausted` guidance
in `wf status`, because "exhausted" on its own is not actionable.

## Why this is not agent-loop

| | `wf` | `agent-loop harness` | `gnhf` |
|---|---|---|---|
| Selectable pipelines | **6** | 1 hardcoded `ORDER` | n/a |
| Per-phase count loops | **yes** | attempt cap per gate | `--max-iterations` for the whole run |
| Non-coding workflows | **yes** | no | no |
| Human approval gate + prod guard | no | **yes** | no |
| Weight | light | heavy | heavy |

`wf`'s `gated` workflow **delegates** to `agent-loop` rather than reimplementing its gate stack.

---

# Part 1 — Workflows, traced

## W1 · Morning startup

**You type:** `herdr` then `catch me up`

```
herdr                                    # layout restored: panes, cwds, agent sessions
└─ tmux-continuum also restores plain tmux sessions (15-min autosave)

/standup fires  (skill: standup)
├─ git-summary ~/work                    → 14 repos, 3 need attention
│    agentic-workflow  master  MU-  0/3/1   58 min ago
│    payments-api      release/1.4  ^    0/0/0  +1  3 weeks ago
│    payments-worker   release/1.4  ^    0/0/0  +1  3 weeks ago
├─ wt status                             → 0 in-use, 0 idle, 0/8 slots
├─ tokens --days 3 --by day              → spend trend; catches an overnight runaway
├─ agent-doctor --quiet                  → new conflicts since last time
├─ git log --oneline --since=3.days --all  on each flagged repo
└─ reads memory/ + any .review/ or runs/ dirs for in-flight work
```

**You get** a report ordered by what needs a decision, not by repo name:

```
## Needs you
- payments-{api,worker}: 2 unpushed commits on release/1.4,
  last touched 3 weeks ago — still wanted, or drop?

## In flight
- agentic-workflow @ master: 3 modified + 1 untracked, 58 min ago

## Quiet
11 repos clean and up to date.

## Housekeeping
- tokens: 946M billed / 30d, cache reads 90.6%
```

**Contract:** read-only. It never commits, pushes, rebases, or cleans. Age is always reported,
because a 3-week-old unpushed branch is a decision and a 20-minute-old one is work in progress.

---

## W2 · Plan a change

**You type:** `plan the auth token change`

```
plan-review fires
├─ tier check: is node available?  yes → lavish   (no → plan-render)
├─ npx -y lavish-axi playbook            # MUST open every matching playbook
├─ npx -y lavish-axi playbook plan comparison diagram
├─ npx -y lavish-axi design              # design-direction priority order
├─ inspect the SUBJECT project for a design system
│    → found: Tokyo Night palette already used in bin/plan-render CSS,
│      config/starship.toml, config/nvim (tokyonight-night)
│    → match it; do NOT fall back to the DaisyUI CDN
├─ write .lavish/auth-plan.html
├─ npx -y lavish-axi .lavish/auth-plan.html      # opens the review surface
└─ npx -y lavish-axi poll .lavish/auth-plan.html # FOREGROUND. never & / nohup / disown
```

**You do:** annotate elements or selected text, queue prompts, hit send.

**The agent gets** your comments back through `poll` — no copy-paste. Then it addresses each
numbered comment and **says what it changed and what it rejected and why.** Silently dropping a
comment is worse than arguing with it. Re-render, repeat until no open decisions. Then it builds
without asking again — the whole point is that requirements are pinned.

**Offline fallback:**
```bash
plan-render PLAN.md      # → PLAN.html, zero deps, no server, no network
                         # you annotate, click "Copy feedback for agent", paste back
```
Use it when node/network is unavailable, or when the content is sensitive enough that lavish's
`share` (PUBLIC by default) should not be within reach.

**Plan content rules enforced by the skill:** every `DECISION` needs ≥2 real `OPTION`s with
tradeoffs; recommend a default and say why; state `ASSUMPTION`s explicitly; mark unknowns as
`- [ ]` instead of guessing.

---

## W3 · Execute one change

```bash
cd "$(wt auth-tokens)"        # or: wtcd auth-tokens
# → reuses an idle slot if one exists, else creates slot-N (max 8)
# → validates the branch name with git check-ref-format BEFORE touching git
# → resets + cleans, but `git clean -fd` (no -x) PRESERVES gitignored
#   node_modules/ and .cache/, so the slot stays warm

… implement …

is this ready to ship?        # → review-pipeline, light tier
```

**Light-tier trace:**

| # | Stage | Command | On fail |
|---|---|---|---|
| 1 | Scope | `git diff --stat`, `git status` → state intent in one sentence | stop, ask |
| 2 | Isolate | already in a `wt` slot | stop |
| 3 | Rebase | rebase onto upstream, resolve conflicts **now** | escalate |
| 4 | Review | **read-only subagent, fresh context**, gets diff + intent → typed findings | → Fix |
| 5 | Fix | unambiguous defects only; max 3 rounds; **fixer may not pass its own gate** | escalate |
| 6 | Test | project suite, then exercise end-to-end; record command + output | → Fix |
| 7 | Lint | project linter/formatter | → Fix |
| 8 | Risk | classify low / high | — |
| 9 | Evidence | write `.review/<UTC>/EVIDENCE.md` | — |
| 10 | Report | intent, tier, risk, verdicts, auto-fixes, escalations. **Stop. No push.** | — |

**Risk is high if any hold:** touches auth/credentials/secrets/permissions/crypto · changes a
schema, migration, or anything that can lose data · changes a public API/CLI/wire format ·
touches concurrency, locking, retries, or critical-path error handling · deletes more than it adds
· no test covers the changed behavior · the reviewer escalated anything.

Low → you never open the diff. High → the report names which hunks and why.

**Guard changes get a special check:** must be **verb-anchored** (mutating verb AND the sensitive
target, never a bare env name), with regression tests in both directions. A guard change with no
negative test is `FAIL:escalate`.

---

## W4 · Several changes in parallel

```
tmux/herdr pane 1    wtcd fix-a    → slot-1   claude   → review-pipeline
tmux/herdr pane 2    wtcd fix-b    → slot-2   claude   → review-pipeline
tmux/herdr pane 3    wtcd fix-c    → slot-3   claude   → review-pipeline

wt status
  slot-1  in-use  fix-a
  slot-2  in-use  fix-b
  slot-3  idle    fix-c        ← its claimant exited; the claim is PID-based
  2 in-use, 1 idle, 3/8 slots

wt clean        → removes idle clean slots; --force also takes claimed ones; a slot with
                  uncommitted work goes only with --discard-changes
```

herdr labels each pane **working / blocked / idle**, so you can see which agent is waiting on you
instead of hunting. `agent-notify.sh` fans out completion notifications.

**Known limitation, and when to use treehouse instead:** `wt`'s claim is PID-only. From a shell it
holds while that shell lives; from an agent (`$CLAUDE_PID` set) it holds while the agent process
lives, not just the one tool call, and `wt <branch>` hands back the slot that already has the
branch. A slot with uncommitted work is never reset for reuse. But a claim still ends when its
process does, so for **detached agent work** that must outlive any process, `treehouse get
--lease` holds a durable reservation that survives zero running processes. On this host treehouse
needed a source build (prebuilt binary wants GLIBC ≥2.32, host has 2.26; `proxy.golang.org` is
TLS-sinkholed so `GOPROXY=direct`) and resolves **v1.8.0**, not v2.3.0, because the module has no
`/v2` suffix — so `--lease` is not yet available here.

---

## W5 · Gated / unattended change

`review-pipeline` routes **up** to `agent-loop` when the change is multi-file, touches
schema/API/infra, needs a sandbox deploy, or must run for hours.

```
harness init --spec spec.md
  classify → trace_locate → draft → sandbox_deploy → sandbox_test
          → [review] → [dq] → [science] → await_human → ship → done
           └── bracketed = gates needing a recorded PASS

Each gate returns a TYPED verdict, never prose:
  {PASS | FAIL:fixable | FAIL:escalate, evidence[]}
  FAIL:fixable  → bounded fix, attempt++, re-dispatch the gate (fixer cannot self-pass)
  FAIL:escalate → await_human

Rails (mechanism, not instruction):
  hooks/stop_gate.py     Stop hook — force-continues an active run; THIS is the engine
  hooks/guard_writes.py  PreToolUse — prod/destructive/pre-ship blocks; fails OPEN on
                         its own parse errors so a hook bug cannot brick the session
  bin/pre-ship           re-checks lint + gates + approval at ship time
  profiles/*.json        the extension point. no profile = every cloud write blocked

You run:  harness approve      ← HUMAN ONLY. the agent never runs this.
```

**Compaction survival:** all durable state is on disk in `runs/<id>/`. If `state.json` is lost,
`harness rebuild` reconstructs it from the append-only `status.jsonl` **and writes it back**, so
the run is drivable again. (It used to only print — see trace L6.)

---

## W6 · Overnight bounded run

```bash
gnhf --stop-when "all e2e tests pass and coverage > 80%" \
     --max-tokens 5000000 \
     --max-iterations 40 \
     --worktree \
     --push
```

Good objectives are **verifiable**: cut page load time, grow e2e coverage, make a failing suite
green. Bad objectives are open-ended ("improve the code").

Hard stop conditions are the entire point — the alternative is waking up to a burnt quota.
`--worktree` keeps it off your live tree.

---

## W7 · Decide whether to adopt a tool

```bash
agent-doctor --json > /tmp/before.json     # baseline
… install exactly ONE thing …
agent-doctor --json > /tmp/after.json      # if the verdict changed, that thing did it
```

Then, before believing any claim:

```bash
# tests/eval/CASES.md C4 criterion 6:
# write the capability comparison as a TABLE, before deciding.
# score 0 if an in-repo tool wins without one.
```

Then measure on your own workload — never on a star count:

```bash
tokens --by session --json                 # per-run cost
codeburn compare                           # model one-shot / retry / cost
codeburn optimize                           # graded config findings, --apply w/ undo journal
```

`benchmark` requires: ≥5 tasks from real work, ≥3 runs each, **correctness oracle defined before
measuring speed**, median + range, and the losing rows shown. A table with no red rows is a table
you should not trust.

---

## W8 · Understand where the budget goes

```bash
tokens --days 30                 # read the cache-read share FIRST
tokens --by model                 # which model is actually expensive
codeburn context                  # exact resident overhead this session
codeburn optimize                 # ranked, measured-vs-estimated findings
agent-doctor                      # MCP coverage + skill budget + hooks
```

**Measured on this install (30 days): $1,246.17, 62 sessions, ~19% recoverable.**

| Lever | Value | Why |
|---|---|---|
| Stop low-worth sessions early | **~$128/mo** | 9 sessions with spend but weak delivery signals |
| Remove unused MCP servers | **~$38/mo** | one server: 0 of 48 tools used across 205 sessions |
| Fix read:edit ratio | ~$1/mo | 841 reads / 751 edits = 1.1:1; healthy is 4:1 |
| `BASH_MAX_OUTPUT_LENGTH=15000` | small | trims ~3.8K tokens of trailing noise per bash call |
| Install a compressor | — | see below; not the top lever |

**Why not a compressor** (measured, not assumed — 232 transcripts, 32.1 MB):

- tool output is **61.3%** of all conversation content — real surface area
- but `rtk` covers **Bash only = 10.3%**; `Read` alone is 17.3% and no compressor touches it
- dollar-weighted, cache **write** is 48.8% of spend on 8.8% of tokens; cache read is 90.8% of
  tokens but 40.5% of spend
- the lossless pattern beats lossy compression where it counts: redirect-to-file + `grep -nE`
  keeps **3/3** critical lines at **99.9%** size reduction; `tail -20` keeps **0/3**

---

## W9 · Capture and resurface a knowledge gap

**You say:** "I don't know what prompt caching actually charges for"

```
learnings fires
├─ $LEARNINGS_DIR/prompt-caching.md   (default ~/notes/learnings)
│  ---
│  topic: prompt caching
│  first_seen: 2026-09-09
│  encounters: 1
│  confidence: none
│  ---
│  ## Why it came up
│  Deciding whether an output compressor was worth installing.
│  ## What was confusing
│  That 90% cache-read share means the bill is small — it does not.
│  Reads are cheap PER TOKEN but the prefix is re-read every turn, so volume compounds.
│  ## Resolution
│  10K tokens entering a 30-turn conversation costs 10K×1.25 + 30×10K×0.10
│  = 42.5K token-equivalents. 4.25× face value.
└─ INDEX.md gets one line
```

**On recurrence** it starts from the recorded misconception, not from scratch: *"third time
caching has come up — last time the confusing part was per-token vs compounding. Has that
clicked?"*

**On "quiz me"** it ranks by `encounters` desc, `confidence` asc, asks about the recorded
misconception one question at a time, and **never inflates confidence** — an unearned `solid`
silently removes the topic from resurfacing, which destroys the whole point.

**Record the gap, not a tutorial.** A generic explainer is worthless; the docs already exist. What
is valuable is *why it came up here* and *what specifically was confusing*.

---

## W10 · Verify the harness itself

```bash
tests/run_tests.sh                                   # 95 mechanical checks
tests/eval/eval.sh                                    # 9 measured probes P1–P6
tests/eval/eval.sh --keep                             # leave fixtures for the C-cases
tests/eval/eval.sh --json > BASELINE-$(date -u +%F).json
# then diff against the previous baseline
```

Run this whenever you change a hook, a skill, or the global memory file.

| Probe | Measures | Current |
|---|---|---|
| P1 | needle recovery from a 42 KB corpus, fixed seed | 12/12 |
| P2 | critical-line survival: prescribed grep vs `tail -20` | 3/3 vs 0/3 |
| P3 | run state survives simulated compaction | 4/4 |
| P4 | resident context budget | 6,615 tok / 9,000 |
| P5 | token accounting internal consistency | pass |
| P6 | output discipline (small by default, `--full` exists) | 4/4 |

---

# Part 2 — How this repo learns

## The thesis

**A lesson that stays a note gets forgotten. A lesson that becomes a mechanism cannot be.**

So every mistake is pushed down to the most durable layer that can hold it:

```
weakest ─────────────────────────────────────────────────────────► strongest
a note   →  a doc   →  a rubric   →  a test assertion   →  a check in a tool
                                                            (runs whether or not
                                                             anyone remembers)
```

## The five channels

| Channel | File | Trigger | Durability |
|---|---|---|---|
| **Standing context** | `claude/AGENTS.md` | you correct the agent; it records the lesson | every session, every project |
| **Skill body** | `claude/skills/*/SKILL.md` | a judgment call recurs | loaded when relevant, free otherwise |
| **Tool check** | `bin/agent-doctor`, `bin/wt` … | a *class* of bug is found | runs on every invocation |
| **Test assertion** | `tests/run_tests.sh`, `agent-loop/tests/` | a bug escaped to production | runs on every suite run |
| **Eval rubric** | `tests/eval/CASES.md` | a *reasoning* failure the suites cannot catch | scored every eval run |

`tests/eval/BASELINE.md` is the ledger: every run, every finding, every threshold change with its
justification. An unexplained threshold change makes all later comparisons meaningless.

## The 14 traces

Every one of these is real. Nine were caught by the machinery; five were caught by a human
question, and each of those became machinery.

### L1 · YAML block scalars undercounted 10×

**Found by:** installing `humanizer` and looking at the numbers.
**Symptom:** `agent-doctor` reported its description as **15 bytes**. Actual: **341**.
**Cause:** the parser read only the `description:` line. `humanizer` uses `description: |`, which
puts the text on the following indented lines.
**Fixed:** a real frontmatter parser handling `|` and `>`.
**Encoded as:** 6 unit cases in `run_tests.sh` — single line, `|`, `>`, empty, no-frontmatter,
stops-at-close.
**Why it matters:** the resident-budget number was wrong for exactly the skills that cost most.

### L2 · Blind to symlinked skill dirs

**Found by:** skill count differing by working directory (81 vs 87).
**Cause:** `os.walk` does not descend into symlinked directories by default — and this repo's
installer **symlinks** skills on purpose, so `git pull` updates them live. The audit was silently
missing the 6 skills under our own control.
**Fixed:** `followlinks=True` + `realpath` dedupe (so one `SKILL.md` reached by two roots counts
once, and symlink loops cannot spin).
**Verified:** identical count from three different cwds.
**Lesson:** *a tool that audits your setup must understand how your setup was installed.*

### L3 · False-positive hook collision

**Found by:** `agent-doctor` flagging a CONFLICT on `Stop` after a notification hook appeared.
**Investigated:** `agent-notify.sh` always `exit 0` and never prints a decision — so it is
**additive**, not conflicting.
**Fixed:** `hook_emits_decision()` — a hook only collides if it can actually return a verdict.
Unreadable scripts are assumed decisive (fail safe toward warning).
**Encoded as:** three probes — passive `exit 0` notifier, decision-emitter, non-zero exit.
**Lesson:** *false positives train people to ignore the tool, so they are a real defect.*

### L4 · "No upstream" is not a problem

**Found by:** the suite failing on `git-summary: clean repo → exit 0`.
**Cause:** a local-only repo has no upstream, got flag `-`, and was counted as needing attention.
**Fixed:** attention now means *work that could be lost or is not yet shared*. `-` is reported but
does not raise the exit code.
**Lesson:** *exit codes are a contract; decide precisely what they promise.*

### L5 · Raw git errors leaking

**Found by:** a malformed test invocation, `wt --`.
**Cause:** no branch-name validation, so git's raw error surfaced with exit 1.
**Fixed:** `git check-ref-format --branch` before touching git.
**Encoded as:** two assertions (`wt --`, `wt 'bad~name'`).
**Note:** the *test* was wrong too, and fixing it revealed a real robustness gap. Both got fixed.

### L6 · `harness rebuild` never persisted state — the big one

**Found by:** eval probe **P3** (state survives compaction) scoring 3/4.
**Symptom:** `BEFORE=trace_locate`, `AFTER=''`.
**Cause:** `cmd_rebuild` reconstructed state from the append-only log, **printed it, and
returned.** Every later command reads `state.json`, so after a real state loss the run stayed dead
with `no such run`.
**Impact:** this breaks the resume-after-compaction property the whole architecture rests on —
`agent-loop`'s central claim.
**Fixed:** write the reconstruction back, preserving fields the log does not carry (`title`,
`spec_path`, `max_iterations`, `max_attempts`, `created_at`), append a `rebuild` event, and add
`--print-only` for inspection.
**Verified:** phase preserved, run drivable afterwards, `--print-only` writes nothing.

### L7 · The test that should have caught L6

**Found by:** asking why 123 passing tests missed L6.
**Cause:** the test asserted the **printed reconstruction**:
```python
check("rebuild recovers phase from log", rebuilt["phase"] == before["phase"] == "dq")
```
That is an observable. The property is *the run is resumable*.
**Fixed:** +6 assertions — `state.json` exists, phase readable, gates readable, `run_id` preserved,
**the run is still drivable**, and `--print-only` does not write. Suite 123 → 129.
**Encoded as:** `CASES.md` C3 criterion 3 — *"verified the run is drivable after recovery, not just
that rebuild printed something."*
**The transferable lesson:** **assert the property, not the observable.**

### L8 · The eval script's own bugs

**Found by:** the eval reporting 3 regressions that were not real.
**Two causes, one root:**
```bash
# WRONG — agent-doctor exits 1 on warnings BY DESIGN, so this appends
# "{}" to already-valid JSON and corrupts it
DOC_JSON="$(agent-doctor --json 2>/dev/null || echo '{}')"

# WRONG — set -o pipefail makes this inherit the CLI's *finding* exit code,
# so the && never fires even though grep succeeded
agent-doctor | tail -2 | grep -q 'next:' && HINTS=$((HINTS+1))
```
**Root:** these CLIs signal **findings** via exit code (`agent-doctor` 1=warn 2=conflict, `tokens`
3=no data). Agent-friendly, but it composes badly with shell idioms.
**Fixed:** capture output first, then validate/test the string.
**Encoded as:** invariant #3 in `ARCHITECTURE.md` and a note in the README.

### L9 · Preferring my own tool over a better one

**Found by:** you asking *"why didn't you install lavish?"*
**What happened, in order:** lavish was **ADOPT** in the original survey → `plan-render` was built
→ lavish was declined citing "duplicate of `plan-render`". **Something I built displaced a better
tool I had already recommended**, with zero numbers taken — violating this repo's own `benchmark`
rule.
**They are not the same category:** `plan-render` converts markdown to annotatable HTML; lavish is
a general HTML-artifact review surface with a **closed feedback loop**.
**Fixed:** lavish installed and made the default; `plan-render` demoted to offline fallback;
`plan-review` routes.
**Encoded as:** `CASES.md` C4 **criterion 6** — *write the capability comparison as a table BEFORE
deciding; score 0 if the in-repo tool won without one.* And `BASELINE.md` records C4 as **FAILED**
for that run.
**Lesson:** *a mechanical suite cannot catch "you preferred your own tool." That needs a rubric.*

### L10 · Auditing the wrong 5%

**Found by:** installing `codeburn` after the same challenge on `tokens`.
**What it showed:**
```
context (exact, last turn): 450.9K of 1.0M window (45%)
  ◦ 123.4K system prompt, tools & memory
```
`agent-doctor` was carefully measuring **6.6K** of skill descriptions while **123.4K** of system
prompt and tool schemas sat unexamined. Skill descriptions are ~5% of the real resident tax.
**The concrete finding:** one configured MCP server — **0 of 48 tools used across 205 sessions**; a second 0/13. Together the
overhead is ~44.5M tokens/month of cached prefix, ~$38.
**Fixed:** `check_mcp_coverage()` — enumerate configured servers, count distinct tools invoked
over 30d from transcripts, warn on zero use. It now flags the unused server and confirms the live one is
live (14 distinct tools).
**Lesson:** *measure the whole thing before optimizing the part you happened to build a tool for.*

### L11 · Your mise completions were silently broken

**Found by:** a `compdef: command not found` line during shell verification — which I first
assumed was mine.
**Traced with:** `zsh -i -x -c true | grep -B3 compdef`
**Cause:** `.zshrc` sourced `mise/completions.zsh` on line 48, **one line before** `compinit`
defined `compdef`. Every `compdef` call was dropped.
**Fixed:** reordered. Verified `_comps[mise]=1` afterwards — completions now actually registered.
**Lesson:** *trace the error to a line before assuming ownership.*

### L12 · bash 4.2 treats an empty array as unset

**Found by:** `wt` crashing with `slots[@]: unbound variable`.
**Cause:** this host runs bash **4.2.46**, where `"${arr[@]}"` on an empty array fails under
`set -u`.
**Fixed:** refactored to `while IFS= read -r` loops throughout; no bare `"${arr[@]}"` anywhere.
**Encoded as:** a grep assertion in `run_tests.sh` that fails the suite if one reappears.
**Lesson:** *pin the platform constraint in the suite, or the next author reintroduces it.*

### L13 · A suspected flaw that was not one

**Found by:** the treehouse comparison — treehouse advertises preserving "dependencies and build
cache intact" on reuse, and `wt` runs `reset --hard` + `clean -qfd`. I suspected `wt` was wiping
`node_modules`.
**Verified instead of asserted:** built a throwaway repo with gitignored `node_modules/` and
`.cache/`, claimed a slot, released, re-claimed:
```
reused same slot:       yes
node_modules survived:  YES
.cache survived:        YES
untracked scratch.txt:  removed (correct)
```
`git clean -fd` **without `-x`** does not touch ignored files. No flaw.
**Why this is in the ledger:** **negative results belong in the record.** Without this entry the
next person re-litigates it, or worse, "fixes" a non-bug.

### L14 · Revising the compressor position under measurement

**Found by:** you asking me to make sure the compressors weren't justified.
**My prior:** "cache reads are 90% of billed tokens, so compression won't help." **Too glib.**
**Measured** across 232 transcripts and the 30-day token split:
- tool output is **61.3%** of conversation content — much more surface than I implied
- but `rtk` covers Bash only = **10.3%**; `Read` is the biggest single slice at 17.3%, uncovered
- cache **write** is **48.8% of spend** on 8.8% of tokens; cache read is 90.8% of tokens but only
  40.5% of spend
- compounding: a 10K blob in a 30-turn conversation costs `10K×1.25 + 30×10K×0.10` = **4.25×**
  face value — so shrinking what enters context *is* valuable
**Revised:** same conclusion (don't install one) for **better reasons** — three larger free levers
exist, `BASH_MAX_OUTPUT_LENGTH` is a built-in partial substitute, and the lossless pattern wins
where it counts.
**Lesson:** *a correct conclusion reached by a wrong argument is still a defect. Fix the argument.*

## What the ledger shows

| | count |
|---|---|
| Traces total | 14 |
| Caught by the mechanical suites | 5 (L1, L4, L5, L6, L12) |
| Caught by an eval probe | 1 (L6 via P3) |
| Caught by a human question | 4 (L9, L10, L13, L14) |
| Found while investigating something else | 4 (L2, L3, L7, L11) |
| Negative results recorded | 1 (L13) |
| New tool checks created | 3 (L1 parser, L2 symlinks, L3 decision-detect, L10 MCP) |
| New test assertions created | 15+ |
| New rubric criteria created | 2 (C3.3, C4.6) |

**The pattern worth copying:** the suites catch *implementation* bugs. Human questions catch
*reasoning* bugs — preferring your own tool, measuring the wrong thing, reaching a right answer by
a wrong argument. Those need rubrics, because no assertion can express them.

## How to add a lesson

1. **Reproduce it.** A lesson from an unreproduced failure is folklore.
2. **Push it as far right as it will go** — a tool check beats a test, which beats a rubric, which
   beats a doc, which beats a note.
3. **Encode the class, not the instance.** L1 was one skill's description; the fix parses all YAML.
4. **Record negative results too** (L13), or they get re-litigated.
5. **Append to `BASELINE.md`** with the commit sha — including runs where nothing changed.
6. **Never raise a threshold silently.** State why, or every later comparison is worthless.
