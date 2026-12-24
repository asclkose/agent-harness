# Agentic Workflow — Setup, Conflicts, and Verdicts

**Status:** v1, 2026-09-07. Companion to a private design doc (which covers the *internal* gated
harness). This doc covers the *personal* workflow layer: terminal, memory, planning, review,
parallelism, orchestration — and a conflict analysis of the OSS repo lists.

**Provenance note:** every star count, install command, hook surface, and license below was
verified against `api.github.com` and the live repo pages on 2026-09-07, not recalled. Where a
claim is the project's own marketing rather than independent measurement, it says so.

---

## 0. What the source actually is

The notes are from **Kun Chen** (`@kunchenguid`, ex-L8 principal Meta/Microsoft/Atlassian,
author of `axi.md`), talk **"L8 Principal's Agentic Engineering Workflow"** (45:46,
`youtube.com/watch?v=iQyg-KypKAA`). Framing is a ship metaphor: assemble the ship (tooling) →
onboard crewmates (memory + skills) → one agent → many agents → hire a first mate (orchestrator).

His thesis, which is the part that matters more than any tool: **stop reviewing every diff.
Behave like an engineering director — spend your attention at the two ends of a task (planning,
quality bar) and let process catch the middle.** He reports 40–50 PRs/day on that basis.

Two decodings of the notes:

- **"gnhv"** is **`gnhf`** — "good night, have fun." That *is* the "give the agent a stop
  condition and let it iterate" tool. Same thing, one entry, not two.
- **"baby menu to track usage limits"** is a usage/quota surface — `quota-axi` in his catalog,
  or `codeburn` as the better-documented alternative.

The canonical stack is five of his own tools, all under `github.com/kunchenguid/*`:

| Capability | Tool |
|---|---|
| Planning + review UX | `lavish-axi` (skill name `lavish`) |
| Validation → mergeable PR | `no-mistakes` |
| Worktree pooling | `treehouse` |
| Bounded autonomous runs | `gnhf` |
| Multi-agent orchestration | `firstmate` |

Plus the environment layer: **WezTerm** (Lua-scripted, hot-reload), **tmux**, **Neovim**,
**`npx skills`** (Vercel's skill manager), **OpenSuperWhisper** (local Whisper voice input; he
cites ~3x faster than typing and has largely stopped typing prompts), and **AXI** as the design
framework for agent-facing tools.

There is a third-party packaging of the checklist at `harish-nair-ai/agentic-workflow-setup`
(MIT, notes only, vendors no code) with a `checklist.md` + `reference.md`. It has been
independently re-run in a clean `node:20-bookworm` container, which caught one real bug — see §6.

---

## 1. Your machine right now (measured, not assumed)

You are on a **dev box** (`dev-host`, RHEL-family Linux, kernel 5.10), SSH'd in
from your laptop. That split matters: **WezTerm runs on your laptop; herdr/tmux/Neovim run on the
dev box.** Nothing in the WezTerm layer belongs on the remote host.

### Already done ✅

- **herdr 0.9.0** installed at `~/.local/bin/herdr`, server running, sockets live in
  `~/.config/herdr/`. It already has a 3-tab / multi-workspace layout persisted in
  `session.json`, with two panes bound to Claude session IDs.
- **herdr↔Claude integration wired**: `~/.claude/settings.json` has a `SessionStart` hook
  running `~/.claude/hooks/herdr-agent-state.sh`, which reports `pane.report_agent_session`
  over the unix socket. This is what makes herdr show per-pane agent status.
- **`~/.tmux.conf`** is already well-configured: `C-a` prefix, `vi` copy mode, mouse on,
  50k scrollback, `|`/`-` splits inheriting cwd, `h/j/k/l` navigation, `H/J/K/L` resize,
  1-based renumbering, status bar. Missing only session *restore* (see §6).
- **`~/.claude/settings.json`** is in good shape: guidance tool allowlisted, work plugins enabled,
  work statusline, `effortLevel: xhigh`, model pinning + fallbacks.
- **`mise`** installed (runtime manager) — this is the key that unlocks half the repo list.
- **`ripgrep`, `jq`, `cargo`/`rustc` 1.80** present.
- **Your own harness** at `<your-workspace>/agentic-harness` — state machine, Stop hook,
  PreToolUse guard, `pre-review`, slop linter, 3 subagents, one completed run (`runs/live-1`).
- **`programming-topics/`** already holds tier-1..tier-5 learning docs — the "central place for
  learnings" from your notes partly exists.

### Missing ❌

- **No global memory file.** No `~/.claude/CLAUDE.md`, no `~/.claude/AGENTS.md`. This is the
  single highest-leverage gap and it costs nothing to fix.
- **No `~/.claude/skills/`, `agents/`, or `commands/`** — zero personal skills. All 46 skills you
  have come from the two work plugins.
- **Neovim MISSING.** Also missing: `fzf`, `fd`, `bat`, `delta`, `starship`, `zoxide`, `atuin`,
  `gh`, `tree`, `lazygit`, `eza`, `uv`, `direnv`.
- **Runtimes too old for most of the repo list:**
  - system `python3` = **3.7.16** — graphify and headroom need **≥3.10**
  - `mise` global node pinned to **16.20.2** (18.20.2 and 20.10.0 installed, **no 22**) —
    caveman and codeburn need **≥22.13**, claude-mem needs **≥20**

> ⚠️ **Do not blindly `mise use -g node@22`.** Node 16 looks deliberately pinned, and the internal build system's
> npm-wrapper packages plus the work CLI on your `PATH` may depend on it. Scope new runtimes
> per-directory (`mise use node@22` inside a tool's dir) or use `mise x node@22 -- <cmd>`.
> Verify with the internal build command on a real package before and after any global change.

---

## 2. The workflow, end to end

```
  ┌─ MORNING ────────────────────────────────────────────────────────────┐
  │ herdr attach → layout restored → /standup skill: rebase workspaces,  │
  │ treehouse status, git summary, catch up on yesterday's contexts      │
  └──────────────────────────┬───────────────────────────────────────────┘
                             ▼
  ┌─ PLAN (your attention #1) ───────────────────────────────────────────┐
  │ voice prompt → agent drafts plan → renders HTML artifact → lavish    │
  │ → you annotate specific elements inline → "Send to Agent"            │
  │ Exit condition: requirements pinned. You leave the browser.          │
  └──────────────────────────┬───────────────────────────────────────────┘
                             ▼
  ┌─ EXECUTE (you are absent) ───────────────────────────────────────────┐
  │ treehouse → isolated worktree per task → agent implements            │
  │ long/overnight: gnhf --stop-when "<condition>" --max-tokens N        │
  │ many at once: firstmate spawns panes, calls treehouse, one agent each│
  └──────────────────────────┬───────────────────────────────────────────┘
                             ▼
  ┌─ VALIDATE (your attention #2 — the quality bar) ─────────────────────┐
  │ no-mistakes pipeline, in a throwaway worktree so your tree is safe:  │
  │   branch → commit → infer intent from the session transcript →       │
  │   rebase onto latest main → ADVERSARIAL REVIEW IN FRESH CONTEXT      │
  │   (self-corrects most bugs; escalates ambiguous/product-affecting) → │
  │   e2e test vs original intent, RECORDING EVIDENCE (shot/video/log) → │
  │   docs → lint → push → open PR w/ Intent + Evidence + Pipeline table │
  │   → keeps babysitting the PR (merge conflicts, CI) until merged      │
  │ Attaches a RISK ASSESSMENT.                                          │
  │   low risk  → you never open the diff                                │
  │   high risk → this is where 100% of your review time goes            │
  └──────────────────────────────────────────────────────────────────────┘
```

Your notes independently reinvented `no-mistakes` almost stage for stage ("fresh session, gets
context on change, fixes obvious errors, escalates ambiguous, tests e2e, background, evidence
document surfacing auto-corrections and why, risk assessment"). That convergence is the
strongest signal on the whole list — and it's also what your `agentic-harness` gate stack
already does for internal work.

**Three non-obvious rules that carry most of the value:**

1. **Adversarial review runs in a *fresh context window*.** An agent reviewing its own work in
   the same context rationalizes it. Same reason your `harness-reviewer` is read-only.
2. **Validate in an isolated worktree, before the PR — never after.** Your the private design doc
   already recorded why: it collapses "code reviews failed late in the pipeline."
3. **Evidence is per-claim, not per-change.** One screenshot/log/link for each assertion in the
   PR body. This is what makes "don't read low-risk diffs" safe rather than reckless.

---

## 3. Can these conflict? Yes — here is the specific damage

Short answer: **the extensions do not sandbox each other.** Claude Code fires *every* registered
hook for an event, all skill `description` lines are resident in every session, and several of
these tools write to the same three files. Overload and conflict are both real, and they are
different problems.

### 3a. Standing context tax — measured on your box

Progressive disclosure defers skill *bodies*, not skill *descriptions*. Your 46 installed skills
average **202 bytes / ~51 tokens** per description line — 9.4 KB (~2.3k tokens) resident in every
session, while their bodies (747 KB, ~187k tokens) correctly stay out.

Extrapolating at your own measured rate:

| Install | Skills | Resident cost, every session, every project |
|---|---:|---|
| today (2 work plugins) | 46 | ~2.3k tokens |
| `+ addyosmani/agent-skills` | +25 | ~+1.3k tokens |
| `+ affaan-m/ECC` | **+286** (+68 agents, +94 command shims) | **~+15k tokens**, plus agents and rules packs |

ECC alone is roughly a **7% permanent tax on a 200k window**, paid before you type anything, and
paid again for every subagent spawn. You said token efficiency is priority #1. ECC is the single
most direct contradiction of that priority on either list. Kun Chen's own cautionary example is
exactly this failure: `andrej-karpathy-skills`, ~177k stars, measured **5% more tokens for worse
output** on his benchmark.

### 3b. Hook collisions — the hard conflicts

| Tool | Hook events it registers |
|---|---|
| **herdr** (installed) | `SessionStart` |
| **your agentic-harness** | **`Stop`** (`stop_gate.py`), **`PreToolUse`** (`guard_writes.py`), `UserPromptSubmit` (optional) |
| **claude-mem** | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, **`Stop`**, `SessionEnd` |
| **rtk** (`rtk init -g`) | **`PreToolUse`** — *rewrites* Bash commands |
| **graphify** | **`PreToolUse`** — intercepts search/read; `--strict` *blocks* first raw read |
| **ponytail** | `SessionStart` + subagent injection (2 Node lifecycle hooks) |
| **caveman** | hooks + statusline + **API proxy** + MCP |
| **codeburn `guard`** | hooks for session cost caps |
| **lavish `setup hooks`** | `SessionStart` |
| **codegraph** | **none** — MCP entry + marker-fenced `CLAUDE.md` section + permission |

Four collisions that actually bite:

1. **`Stop` × 2 → your overnight engine breaks.** `claude-mem` registers `Stop`; your
   `stop_gate.py` *force-continues an active run* — that hook **is** the hours-long engine. Two
   Stop hooks both returning a decision makes continue-vs-halt a coin flip. **Hard conflict.
   Do not install claude-mem while the harness is live.**

2. **`PreToolUse` rewriter under a `PreToolUse` security guard → guard bypass.** `rtk` rewrites
   `git status` → `rtk git status`. Your `guard_writes.py` blocks prod/destructive commands by
   pattern-matching command *text*. Stacking a rewriter beneath a text-matching guard means the
   text the guard inspects is not reliably the text that runs. That is a **security regression,
   not a style issue**. Never put a command rewriter under `guard_writes.py`.

3. **`PreToolUse` read-blocking vs internal-build orientation.** graphify `--strict` blocks the session's
   first raw source read and redirects it to the graph. In an internal-build workspace the agent *must*
   read `Config`, `package.json`, and `README.md` to orient. Expect friction; leave `--strict` off.

4. **Statusline is a single slot.** caveman installs a statusline badge; yours is
   `claude work-statusline`. One wins — you'd silently lose the work statusline.

`SessionStart` × 4 (herdr + lavish + ponytail + claude-mem) is *additive*, not fatal — all run.
But it adds latency and injected context to every session start, and note that
`herdr-agent-state.sh` says: *"managed by herdr; reinstalling or updating the integration
overwrites this file."* Any tool that rewrites `settings.json` wholesale clobbers your herdr
wiring and your model pinning.

### 3c. Semantic conflicts — two always-on skills giving opposite orders

- **`ponytail` vs `addyosmani/agent-skills`.** ponytail's ladder is YAGNI-first, "the best code is
  the code you never wrote," and it *injects itself into subagents*. agent-skills ships
  `spec-driven-development`, `test-driven-development`, `constraint-driven-development`,
  `documentation-and-adrs` — all of which deliberately *add* artifacts. Both are ambient. The
  model will arbitrate nondeterministically per turn. Pick a lane.
- **`caveman` skill vs `lavish`/`archify`.** caveman instructs the agent to answer in terse
  "caveman" prose. lavish and archify exist to produce *rich* HTML artifacts. Directly opposed.
- **`humanizer` vs `documentation-and-adrs`.** Minor, but they pull opposite ways on structure.

### 3d. Compression stacking — compounding loss, no oracle

`rtk` (bash output) + `headroom` (tool outputs/logs/files/RAG) + `caveman` proxy (all payloads
in flight) all sit on **the same data path**. This does not add up to 90% savings; it multiplies
lossy transforms, each with its own truncation policy and no shared ground truth. When the agent
misses the one line containing `BuildDirectoryNotFoundException`, you cannot tell which layer
ate it.

Two things make this worse here specifically:

- `rtk` admits token counts are estimated as `bytes / 4`, and its hook **only fires on Bash** —
  `Read`/`Grep`/`Glob` bypass it entirely. So coverage is partial and inconsistent.
- `caveman`'s README is admirably honest that one benchmark case got **9.9% *worse***, that the
  skill costs ~1–1.5k input tokens/turn to save output tokens, and that issue #550 was an
  irreproducible regression. Its own advice: *"Measure your own setup before you tell your boss
  anything."*

**And you already have the lossless version of this.** Your `CLAUDE.md` internal build guidance is
"redirect `internal-build` to a log file, then `grep`/`tail` it." That gets the same context savings
with zero information loss and zero new dependency. **Install at most one compressor, and only
after `codeburn` shows you where tokens actually go.**

### 3e. Category duplicates — pure waste

- **`graphify` vs `codegraph`** — same product. Two indexes, two `CLAUDE.md` injections, two
  rebuild-on-commit paths, and graphify's `PreToolUse` interceptor would fight codegraph's MCP.
  **Pick exactly one.**
- **`claude-mem` vs the memory system already running in this session**
  (`~/.claude/projects/-your-workspace/memory/` + `MEMORY.md` index). Two competing
  persistent-memory layers, both auto-injecting, writing different files.
- **`ECC` vs everything** — it bundles agents + skills + memory ("instincts") + security
  (AgentShield) + rules packs, overlapping nearly every other item on both lists *and* your own
  `agentic-harness` gates *and* the internal guidance rules already in `~/.claude/rules/`.

### 3f. Multiple writers to `CLAUDE.md`/`AGENTS.md`

codegraph writes a marker-fenced section; graphify writes to `CLAUDE.md`/`AGENTS.md`; ECC installs
rules packs. That file loads in **every** session, so silent growth there is the most expensive
kind of bloat — and concurrent writers produce merge conflicts in your highest-leverage file.

---

## 4. Work-environment blockers nobody's list mentions

1. **`no-mistakes` and `firstmate` both terminate in "open a GitHub PR." That step does not exist
   for internal build packages.** Internal code review goes through the internal review tool, not PRs. `gh` isn't even
   installed. So for internal work: **adopt their *stages* into your existing harness** (you
   already have `bin/pre-review` as the review-side analog) and install `no-mistakes` only for personal
   GitHub repos. Do not expect the PR-babysitting stage to work internally at all.
2. **Data egress, on a host holding internal source with SSO-authenticated MCP tools in-session:**
   - `lavish share` publishes to third-party **ht-ml.app**, *public unless* `--password`.
   - `graphify` keeps **code** local (tree-sitter) but sends **docs/PDFs/images** to an LLM backend.
     Use `--code-only`. Its README also self-contradicts on whether query logging is on by default.
   - `caveman` puts a **proxy on the model API path** and has **telemetry on by default**
     (`caveman telemetry off` / `DO_NOT_TRACK=1`). Engine/proxy are **BSL-1.1, not OSI open source**.
   - `claude-mem` default install does a **browser sign-in provisioning a hosted key**, offers
     cloud sync to `cmem.ai`, and its README **promotes a crypto token (CMEM)** unrelated to the
     software. That last item alone is a trust disqualifier for this host.
   - `codeburn` is genuinely local-first for the CLI; only the desktop/tray app can send bucketed
     daily snapshots, after a consent screen.
3. **The internal guidance service was not queried (MCP server unavailable in this session).** Your `settings.json`
   allowlists a guidance-search tool, but the server isn't loaded here. Standard internal security / least-privilege
   guidance is applied instead. **Run a real guidance pass before any of these touch credentials,
   internal source egress, or the run-as role.**
4. **Your own recorded evidence applies directly.** the private design doc §8: *"We observed two of
   the five cloned repos auto-register skills into the session on clone."* Cloning is not inert.
5. **All these repos were created Jan–Jun 2026 and pushed today.** Star counts are *real* — I
   confirmed via `api.github.com`, not the page badges: ECC 252,738 · ponytail 130,867 · graphify
   115,674 · agent-skills 92,804 · rtk 79,300 · headroom 69,989 · archify 52,748. But real
   popularity at eight months old means **no track record and high churn**, not vetting.

---

## 5. Verdicts

Ranked by (value to your stated goals) ÷ (blast radius). "Advantage" is what you actually gain.

### ADOPT — high value, low blast radius

| Tool | Advantage | Notes |
|---|---|---|
| **Global memory file** | Costs nothing, improves every session in every project | §6 Phase 0 |
| **`herdr`** ✅ already in | Layout survives SSH drops; per-pane working/blocked/idle; worktree + notification subcommands; remote machines in one window | Apache-2.0, 36.1k★, Rust, single binary. Already wired. Just learn it. |
| **`treehouse`** | Fixes the worktree *lifecycle* you flagged: `treehouse` drops you in a fresh worktree, `treehouse status` marks in-use vs idle, closing a tab releases one, next run **reuses an idle one**. Every stale worktree is debt. | Read `install.sh` before running |
| **`gnhf`** | Your "good night have fun" note, exactly: `--stop-when`, `--max-iterations`, `--max-tokens`, `--worktree`, `--push`. **Hard stop conditions** are its edge over built-in `/goal` — no waking up to a burnt quota. | `npm install -g gnhf`, plain registry install |
| **`lavish`** | Turns plan review from "wall of markdown" into element-pinned annotation with Send-to-Agent. Directly your "WAY BETTER reading experience" note. | Scanners flag it High Risk because each call runs `npx -y lavish-axi` live. **Never `share` without `--password`.** |
| **`codeburn`** | **Do this before any compressor.** Local-first, parses `~/.claude/projects/*/**.jsonl`; `optimize` audits your `~/.claude` setup (CLAUDE.md size, MCP servers, unused skills); `guard` sets cost caps; `compare` benchmarks models. Answers "where do my tokens go" with data. | Needs Node ≥22.13. Use CLI, skip the desktop app. |
| **AXI principles** | The highest-leverage *idea* on either list, and free. He measured the GitHub **MCP server at ~3x tokens and >2x latency vs a CLI** for identical tasks, and ~40% saved by dropping JSON for a compact format. Applies directly to internal tooling: **prefer thin CLIs over MCP servers**, return 3–4 fields by default with a `--full` escape hatch, pre-compute aggregates, emit structured errors, suggest next commands. | `axi.md` |

### PILOT — real value, needs a decision or a gate

| Tool | Advantage | Gate |
|---|---|---|
| **`no-mistakes`** | Your reinvented pipeline, already built | **PR stage doesn't exist internally.** Use on personal GitHub repos; port the *stages* into `agentic-harness` for internal work |
| **ONE of `codegraph` / `graphify`** | Replaces grep-and-read with call paths + blast radius | **`codegraph` is the safer pick here**: no lifecycle hooks, SQLite-local, no LLM needed, auto-sync with a stale-file warning. graphify is richer (docs/PDFs, Leiden communities, HTML report) but installs `PreToolUse` interceptors. Never both. |
| **`addyosmani/agent-skills`** | 25 well-scoped lifecycle skills, MIT, +~1.3k resident tokens | Install *selectively*. Conflicts with ponytail. |
| **`ponytail`** | Genuinely counters agent over-engineering; excludes safety/security/a11y from cuts | Conflicts with the TDD/spec skills above. Pick one philosophy. |
| **`archify`** | Diagrams for your evidence documents | Pairs well with lavish; low risk (produces HTML) |
| **`humanizer`** | Strips AI tells from code review descriptions | Pure markdown skill, ~zero risk |
| **`firstmate`** | The orchestrator; spawns panes, calls treehouse, runs no-mistakes per crewmate | **Last, not first.** Needs `gh`; its `AGENTS.md` is ~108KB and includes a `yolo` auto-merge-approval flag. Onboarding is a conversation only you can answer. |
| **at most ONE compressor** | `rtk` is the least invasive (per-command, reversible, Apache-2.0) | Only after codeburn shows the actual hot spot |

### SKIP

| Tool | Why |
|---|---|
| **`affaan-m/ECC`** | ~15k resident tokens for 286 skills + 68 agents — directly defeats your #1 priority. Overlaps your harness, the internal guidance rules, and half of both lists. Star badges are served from `api.ecc.tools` (the API count does corroborate them, but self-hosted badges are worth noting). |
| **`claude-mem`** | `Stop`-hook conflict breaks your overnight engine; duplicates your live memory system; hosted key + cloud sync; **crypto token promoted in the README**. |
| **`caveman`** | Proxy on the model API path + telemetry on by default + BSL-1.1 engine + README-admitted regressions. Wrong risk profile for a host with internal source. |
| **`headroom`** | Redundant with rtk and with your existing lossless log-to-file pattern. Needs Python ≥3.10. |
| **`ScrapeGraphAI`** | AI web scraper. Unrelated to this workflow. |
| **`humanlayer/advanced-context-engineering...`** | Not a tool — it's a paper. **Read it, don't install it.** 2.6k★ is the only honest number on either list. |

---

## 6. Setup, in dependency order

Each phase is independently useful. Stop wherever the value runs out.

### Phase 0 — the free wins (do today, ~20 min)

**1. Global memory file.** This is your biggest gap.

```bash
touch ~/.claude/AGENTS.md
ln -s AGENTS.md ~/.claude/CLAUDE.md      # one file serves Claude Code + AGENTS.md-convention agents
```

Keep it **under ~30 lines**. Everything in it enters the system prompt of every session in every
project — bloat here is a silent tax. Seed it with only what you have evidence for. His two
load-bearing rules, both worth copying because they're mechanism-level, not taste:

- *Don't weight estimated "development cost" heavily in technical decisions.* Models estimate on
  human timescales (trained on human data) but *build* in minutes — that mismatch biases them
  toward cheap, low-quality designs.
- *Before fixing a bug, reproduce it end-to-end as close to real user experience as possible.*
  Agents default to unit tests, which routinely miss the actually broken behavior.

Then add an empty `## Personal preferences` section and **let it grow by correction** — when an
agent gets something wrong, correct it and tell it to record the lesson. Do not hand-author it.

**2. Project memory files.** Per your notes: project context, repo layout, terminology, how key
components work, **and end-to-end testing instructions** (the most important section). These
*should* be verbose. When one gets bloated, tell the agent to extract a conditionally-relevant
section into a project skill — progressive disclosure means it then costs nothing until needed.
`<your-workspace>/agentic-harness/CLAUDE.md` already exists as a model.

**3. tmux session restore** (your "bring back the whole layout on attach" note). herdr already
does this for herdr sessions; add it for plain tmux:

```bash
git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm
```
Append to `~/.tmux.conf`, then `prefix + I` to install:
```tmux
set -g @plugin 'tmux-plugins/tpm'
set -g @plugin 'tmux-plugins/tmux-resurrect'
set -g @plugin 'tmux-plugins/tmux-continuum'
set -g @continuum-restore 'on'
setw -g mode-keys vi          # already set — kept for clarity
run '~/.tmux/plugins/tpm/tpm' # must be the LAST line
```

**4. Relative line numbers** (your note — for `11k`-style jumps). In `~/.vimrc` now, and in
Neovim later:
```vim
set number relativenumber
```

**5. Baseline your tokens before optimizing anything.** You can't do token engineering without a
measurement.
```bash
mise x node@22 -- npx codeburn            # dashboard
mise x node@22 -- npx codeburn optimize   # audits your ~/.claude setup for waste
```

### Phase 1 — the environment layer

**On your laptop (not the dev box): WezTerm.** Config is a Lua *script*, not a static file,
so it can hold conditional logic, and it hot-reloads on save. Identical on macOS/Linux/Windows.
Point it at the dev box and let herdr own the remote panes.

**On the dev box**, install the search/navigation layer you asked for. Use `mise` so you
don't fight the system package manager:
```bash
mise use -g neovim@latest ripgrep@latest fd@latest fzf@latest bat@latest starship@latest zoxide@latest
```
- **Neovim** — modal editing, `<space>s` grep / `<space>f` fuzzy-find, relative-number jumps.
  For scrolling and searching agent output, this is the "text is the interface" payoff.
- **fzf + fd** — your "file search config and file tree config."
- **starship** — your "customize the look of the terminal" note. Replaces the hand-rolled
  `PROMPT` in `~/.zshrc`.
- **zoxide** — `z <partial>` jumps between the 16 dirs under `<your-workspace>`.

**Voice input (his single biggest personal multiplier): OpenSuperWhisper** — free, open source,
Whisper running **locally**, not cloud. Runs on your **laptop**. He cites ~3x faster than typing
and now types only URLs and file paths. Put your project names in its initial-prompt vocabulary
setting so dictated terms like "gnhf", "herdr", "graphify" transcribe correctly.

### Phase 2 — the tools (install only what maps to a live pain point)

Order: `treehouse` → `gnhf` → `lavish` → `no-mistakes` → `firstmate`.

**STOP means: fetch the script, read it yourself, then run it.** An earlier blanket "yes, install
things" does not cover a specific curl'd URL. If the harness re-prompts, honor the re-prompt.

```bash
# treehouse — worktree pooling            [STOP: read before running]
curl -fsSL https://kunchenguid.github.io/treehouse/install.sh -o /tmp/th-install.sh
less /tmp/th-install.sh && sh /tmp/th-install.sh

# gnhf — bounded autonomous runs          (plain registry install)
mise x node@22 -- npm install -g gnhf

# lavish — planning/review UX
#   the trailing -y is MANDATORY: without a TTY the installer's method prompt
#   hangs forever and the skill silently never installs (verified in a clean container)
npx --yes skills add kunchenguid/lavish-axi --skill lavish -g -y

# no-mistakes — validation pipeline       [STOP: read before running]
curl -fsSL https://raw.githubusercontent.com/kunchenguid/no-mistakes/main/docs/install.sh -o /tmp/nm-install.sh
less /tmp/nm-install.sh && sh /tmp/nm-install.sh

# firstmate — orchestration               [LAST; needs gh; STOP before running]
git clone https://github.com/kunchenguid/firstmate ~/tools/firstmate
# then, only when you're ready for a ~108KB AGENTS.md and an onboarding conversation:
#   cd ~/tools/firstmate && claude
```

Verify:
```bash
which no-mistakes treehouse gnhf
gnhf --version; treehouse --version; no-mistakes --version
ls ~/.agents/skills/lavish/SKILL.md 2>/dev/null || ls ~/.claude/skills/lavish/SKILL.md
```

**Install one at a time and run a real task between each.** That is the only way to attribute a
regression to a specific tool — which is the entire lesson of §3.

### Phase 3 — the skills you have to write yourself

No repo covers these. All four are `~/.claude/skills/<name>/SKILL.md`.

| Skill | What it does |
|---|---|
| **`/standup`** | Your morning note: restore layout, `treehouse status`, rebase workspaces, summarize git changes across `<your-workspace>/*`, check pipelines, and **catch you up on yesterday's active contexts** from the memory dir + session transcripts. |
| **`/git-summary`** | "Easy to read summary of all git changes off a workspace" — one pass over every package under `src/`, grouped by package. |
| **`/benchmark`** | Your comparison-benchmark skill: same task, two tools/models, report tokens + wall-clock + cost. Feed it `codeburn compare` output. Build this *before* you evaluate any compressor. |
| **`/learnings`** | Your "central place for learnings": when you say you don't know something, append it to `programming-topics/` (which already has tier-1..5), and surface it back when the topic recurs or you have idle time. |

Install Anthropic's **skill-creator** skill first so the agent knows the format; manage with
`npx skills`. Then do periodic cleanup: **move conditionally-relevant memory-file sections into
skills.** That's the mechanism that keeps the always-loaded layer small.

---

## 7. Learnings (the durable part)

1. **Attention goes at the two ends.** Planning and the quality bar. Process catches the middle.
   Everything else here is plumbing for that one idea.
2. **Never review a low-risk diff.** That's only safe with per-claim evidence and an explicit
   risk assessment attached. Build the evidence mechanism *before* you grant yourself permission
   to skip review.
3. **Adversarial review must run in a fresh context window.** Same context = rationalization.
4. **Self-report is not ground truth.** A reviewer that can also fix will fix and pass itself.
   Keep it read-only. (You already encoded this.)
5. **Bounded autonomy beats unbounded loops.** `--stop-when` + `--max-tokens` is the difference
   between an overnight run and a burnt quota.
6. **Every stale worktree is debt.** Pool and reuse them; don't accumulate.
7. **Memory files grow by correction, not by authoring.** Correct the agent live, tell it to
   record the lesson. Ask it to update memory as a habit.
8. **The always-loaded layer is a tax; the on-demand layer is free.** Global memory small,
   project memory verbose, conditional knowledge in skills. This one principle decides most
   install/skip calls in §5.
9. **Star count is not evidence.** 177k stars, 5% more tokens, worse output. Demand published
   methodology, then measure on your own setup.
10. **Prefer a thin CLI over an MCP server** for tools you build. ~3x tokens and >2x latency for
    the same task is a large, repeatable penalty.
11. **Measure before you optimize.** You cannot do token engineering without a token baseline.
    `codeburn` before `rtk`, always.
12. **Compressors don't compose.** Lossy layers on one path multiply information loss and destroy
    your ability to debug what went missing. At most one, closest to the source.
13. **Hooks are the real conflict surface, not skills.** Skills cost tokens; hooks change control
     flow. Audit `Stop` and `PreToolUse` before every install.
14. **A command rewriter under a security guard defeats the guard.** Order-dependent text
     matching is not a security boundary.
15. **Install one at a time, with a real task in between.** Otherwise you cannot attribute a
     regression, and you will keep the wrong tool.

---

## 8. Open questions

- Which pain point is actually most acute right now — review throughput, parallelism, or overnight
  runs? Phase 2 order should follow that, not this doc's order.
- Is Node 16 load-bearing for your internal build packages? Determines whether `mise use -g node@22` is
  safe or has to stay scoped.
- `ponytail` or the `agent-skills` spec/TDD family? They can't both be ambient.
- For internal work, do you want `no-mistakes` *stages* ported into `agentic-harness/bin/harness`
  as new gate types, given the internal code review tool has no PR concept?
