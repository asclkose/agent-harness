---
name: workspace-tools
description: Reference for the local agent workflow CLIs - wt (git worktree pool), git-summary (multi-repo status), tokens (agent token/cost accounting), agent-doctor (extension conflict audit). Use before hand-rolling git worktree, looping over repos, or estimating agent token spend.
---

# Workspace tools

All four are local, dependency-free, and agent-ergonomic: a few fields per row by default,
`--json` for machine reading, `--full` to stop truncating, and a `next:` hint on the last line.
Non-zero exit means "something needs attention", not "crashed" — read the specific code.

## `wt` — git worktree pool

Reuses idle worktrees instead of accumulating stale ones. Claims are PID-based, so a slot frees
itself when the shell that claimed it exits.

```bash
wt                    # claim an idle slot (or create one); PRINTS THE PATH
wt <branch>           # claim, and check out / create <branch>
wt status             # every slot: in-use vs idle, branch, claim label
wt release [path]     # release a claim (default: worktree containing $PWD)
wt clean [--force]    # remove idle slots, prune stale git metadata
```

- `wt` prints a path and cannot change your shell's directory. Use `cd "$(wt feature-x)"`, or the
  `wtcd` shell function if installed.
- `clean` refuses to remove a slot with uncommitted changes or a live claim unless `--force`.
- Exit 3 = pool exhausted; raise `WT_MAX_SLOTS` (default 8) or free a slot.
- **Use this for every parallel task and before any validation run.** Never validate a change in
  the user's live working tree.

## `git-summary` — multi-repo status

```bash
git-summary [path]       # default: $PWD, depth 4
git-summary --dirty      # only repos needing attention
git-summary --json
```
Flags column: `S`taged `M`odified `U`ntracked s`T`ashed `^`ahead `v`behind `-`no-upstream.
Exit 1 means at least one repo needs attention. Prefer this over looping `git status` yourself.

## `tokens` — where the tokens went

Parses Claude Code transcripts locally; nothing leaves the machine.

```bash
tokens                          # last 7d by project
tokens --by model|day|session|branch
tokens --days 30 --json
```
- **Read the cache-read share.** Cache reads are typically the large majority of billed tokens
  and are much cheaper than fresh input, so a big token number is not automatically a big bill.
- Models missing from `config/pricing.json` are counted but excluded from cost and listed as
  unpriced. The estimate is partial by design rather than silently wrong.
- Exit 3 = no data in the window; widen with `--days 0`.

## `agent-doctor` — extension conflict audit

```bash
agent-doctor            # human report
agent-doctor --json     # exit 0 clean / 1 warn / 2 hard conflict
```
Checks hook collisions (`Stop` and `PreToolUse` are control-flow events — two owners means
undefined behavior), guard-bypass risk from command rewriters, resident skill-description token
cost, memory-file size, single-slot settings, duplicate tool categories, and runtime versions.

## `whiteboard` — review boards without installing an MCP server

```bash
whiteboard status                               # signed-in user, site reachable (exit 2 = unavailable)
whiteboard call session_get_instructions        # the server's authoring guide: read it first
whiteboard call session_list '{}'               # one read-only call
python3 my_board.py                             # writes go through `whiteboard pipe` (JSON lines)
```
The server comes from the workspace config (`wf config` → `whiteboard`) and is cached in the
harness `.cache/`. Write a board through **one** `whiteboard pipe` session: the server ends an
activity (the reader's "agent is drawing" signal) when its process exits. The pr-review workflow
draws every PR here first.

**Run this before and after installing any agent extension.** If the verdict changes from clean
to conflict, the thing you just installed is the cause.

## `qmd` — local hybrid search over markdown (third-party, adopted 2026-10-27)

[tobi/qmd](https://github.com/tobi/qmd) (MIT) is not one of the harness tools. Install it with `npm install -g @tobilu/qmd`. It runs fully locally: BM25, vectors, a reranker, and three small GGUF models on CPU (~2 GB, cached in `~/.cache/qmd/models`). Use it as a **CLI, not an MCP server**: an MCP schema costs tokens on every turn.

- **Index:** `qmd init` at the workspace root creates a project-local `.qmd/` (config `index.yml` + `index.sqlite`), which every command run inside that tree picks up. Collections, masks, `ignore:` globs and per-path `context:` descriptions live in `index.yml`. Exclude private folders there.
- **Refresh:** `qmd update` takes under a second and re-scans the files. `qmd embed` takes minutes on CPU and vectorizes new or changed chunks. Run both from an end-of-day routine. The index is a cache rebuildable from the files, never a source of truth.
- **Query:**
  - `qmd query "<question>"` is the hybrid mode: query expansion + BM25 + vectors + rerank.
  - `qmd search "<terms>"` is keyword-only and needs the words to appear in the file, so paraphrases miss.
  - `-c <collection>` scopes a query, `-n` caps results, `--format json --full-path` gives machine-readable output, and `qmd get <path>:<line>` opens a hit.
- **When:** grep first for exact identifiers. Use qmd when grep finds nothing, or when the question's wording may differ from the notes'. On CPU the reranker dominates latency (measured 2026-10-27, 16 vCPU, no GPU: `qmd query` ~52 s, `qmd query --no-rerank` ~1.5 s, `qmd vsearch` ~1.8 s), so default to `vsearch` or `--no-rerank`. On a 220-file vault, qmd alone matched single-shot grep (12-14/20 hit@5), but it finds different things: grep plus `vsearch` reached 17/20. Measure before trusting it on a new corpus: write a small hit@5 eval of real questions against grep (see the work repo's `harness/memory-systems/qmd_eval.py` for a template).
- **No GPU:** set `QMD_FORCE_CPU=1` (or pass `--no-gpu`) so llama.cpp doesn't probe a GPU that isn't there.

## Conventions when writing new tools here

Assume an agent is the caller: 3-4 fields per row by default with `--full`, pre-computed
aggregates so the caller does not sum rows, an explicit sentence when a result set is empty,
structured errors with meaningful exit codes, and a suggested next command. Prefer a thin CLI
over an MCP server — MCP schema overhead is paid on every turn whether the tool is used or not.
