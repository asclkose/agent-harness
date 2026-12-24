# Host setup: notifications and shell autocomplete

Host-specific knowledge that **cannot be derived from the code**, written for the next agent that
has to configure or repair this environment. `install.sh` automates the parts that can be
automated; this file explains the parts that need a human decision, a GUI toggle, or an
understanding of *why* the obvious configuration silently does nothing here.

Read this before touching `~/.zshrc`, `~/.config/herdr/config.toml`, or the hooks in
`~/.claude/settings.json`.

**The environment, in one paragraph.** The author works on a headless Linux dev box over
SSH from **iTerm2 on macOS**, inside **herdr** panes (herdr is a terminal workspace manager for
AI agents; its prefix is `ctrl+b`). There are usually 4+ concurrent Claude sessions in separate
panes plus 8+ detached tmux sessions. Critically, **the herdr server *and client* both run on the
dev box** — this is plain `ssh` + `herdr`, not `herdr --remote` with a local client. Almost
every surprise below follows from that one fact.

---

## 1. Agent completion notifications

### The trap: "delivered" does not mean "seen"

`herdr notification show` returns `{"shown":true}` and the server logs `outcome="ok"` **even when
nothing reaches a human**. That is an acknowledgement that herdr accepted the dispatch, nothing
more. Do not treat it as evidence.

The original config was `[ui.toast] delivery = "system"`, documented as "ask the OS notification
service directly." Because the client runs on the dev box, that asked *the host OS* for a
desktop popup. No `DISPLAY`, no notification daemon — dropped silently, twelve times, while every
log said success.

| `[ui.toast] delivery` | What it does here | Verdict |
|---|---|---|
| `system` | asks this headless host's OS | **dead**, fails silently |
| `terminal` | emits OSC through the pane → SSH → iTerm2 | **correct** |
| `herdr` | in-app toast inside the TUI | visible, but only while you're looking at herdr |
| `off` | nothing | — |

`[ui.sound]` is off for the same reason: playback failed with *"no mp3-capable audio player
available"*, and even with `mpg123` installed the sound would come out of the **remote host's**
speakers. Check `~/.config/herdr/herdr-client.log` — that this log exists on the dev box at
all is the proof the client is not local.

### Two reloads, not one

`herdr server reload-config` **only reloads the server.** The attached client keeps its old
settings — verified by a sound still firing after a successful reload. To load client-side keys
(`[ui.toast]`, `[ui.sound]`) press **`ctrl+b` then `shift+R`**, or detach and reattach. Forgetting
this looks exactly like "the config change didn't work."

### Manual steps no script can do

1. **`ctrl+b` `shift+R`** in herdr after any `[ui.*]` change.
2. **macOS System Settings → Notifications → iTerm2 → style = "Alerts", not "Banners."** Banners
   auto-dismiss in ~5s. Alerts stay until clicked. This is the setting that actually delivers
   "persists until I acknowledge it"; no amount of config on the Linux side substitutes for it.

### The hooks, and why the ack matters

`install.sh` symlinks `claude/hooks/agent-notify.sh` → `~/.claude/hooks/`. It deliberately does
**not** write the `~/.claude/settings.json` entries: that file holds credential config, model
overrides, and plugin state, and clobbering it is not worth the convenience. Wire these by hand
once (via `/hooks` or by editing the file):

| Event | Arg | Fires when |
|---|---|---|
| `Stop` | `done` | a session finishes its turn |
| `SubagentStop` | `subagent` | a Task subagent finishes |
| `TaskCompleted` | `task` | a background task finishes |
| `Notification` | `attention` | permission prompt / question waiting |
| `UserPromptSubmit` | `ack` | **you type at that session — this clears its notice** |

The `ack` hook is the whole design. A notice is written to
`~/.claude/notifications/pending/<session_id>.json` and removed only when you submit a prompt to
*that* session, so it survives until you actually come back to the agent rather than until a popup
times out. No daemon, no polling — the acknowledgement signal is a hook that already fires. Omit
`UserPromptSubmit` and notices accumulate forever.

`install.sh` warns when the hook is linked but unreferenced in settings.json, because a
linked-but-unwired hook looks installed and is inert.

### Design constraints to preserve if you change this

- **Record before delivering.** The pending file is written *before* the popup is attempted, so a
  crash mid-delivery cannot lose the notice. This is why pending records have no `delivery` field
  and history records do — not an inconsistency, and `agent-notifs --full` guards for it.
- **Log what delivery did, not that it was tried.** v1 logged before the focus gate and before
  delivery, so a full log looked like proof while nothing had reached a screen. Every history
  record carries `delivery`: `["herdr"]`, `["suppressed:pane-focused"]`, `["none"]`. A test asserts
  the field is always present; `agent-notifs --undelivered` reads it.
- **Popups are gated on pane focus; the pending record never is.** Suppressing the record for a
  focused pane would drop exactly the completions that land as you look away.
- **Synchronous, not `async`.** Measured at 55 ms. A notification cut off at turn end is worse
  than 55 ms of latency.

### Verify it

```bash
agent-notifs                     # pending notices; exit 1 means something is waiting
agent-notifs --history 20        # was anything delivered, and through which channel?
agent-notifs --undelivered       # notifications that reached no channel at all
grep -c agent-notify ~/.claude/settings.json   # 5 expected; 0 means the hooks are unwired
tail -5 ~/.config/herdr/herdr-client.log       # client-side delivery errors land here
```

To test the hook without polluting real state, set `CLAUDE_NOTIF_DIR`:

```bash
D=$(mktemp -d); echo '{"session_id":"t","cwd":"/tmp"}' \
  | CLAUDE_NOTIF_DIR=$D bash ~/.claude/hooks/agent-notify.sh done
CLAUDE_NOTIF_DIR=$D agent-notifs --full; rm -rf $D
```

---

## 2. Shell autocomplete (inline autosuggestions)

Greys out the rest of a command as you type, from what you have run before —
[zsh-autosuggestions](https://github.com/zsh-users/zsh-autosuggestions), pinned to `v0.7.1` at
`~/.zsh/zsh-autosuggestions`.

### The trap: this host shipped with no shell history

`HISTFILE` was unset, `SAVEHIST=0`, and `~/.zsh_history` did not exist. Nothing survived closing a
pane, and `ctrl-r` only ever saw the current session.

**Installing the plugin alone therefore "works" and suggests nothing, forever.** History config is
not an optional nicety here, it is the data source. Fix it first, in the always-safe part of the
zshrc block (history applies to more than interactive shells):

| Option | Why |
|---|---|
| `HISTFILE` / `HISTSIZE` / `SAVEHIST=100000` | the file has to exist and be large |
| `INC_APPEND_HISTORY` | write per command — **panes here get killed abruptly**, and exit-time writes lose everything |
| `SHARE_HISTORY` | every pane sees every other pane's commands, so a fresh pane is immediately useful across many agents. **Cost: up-arrow can surface another pane's command.** Comment out this one line for per-pane up-arrow |
| `HIST_IGNORE_SPACE` | a leading space keeps a command out of history — **the only escape hatch for a pasted token or password.** A test treats losing this as a finding |
| `HIST_IGNORE_ALL_DUPS`, `HIST_EXPIRE_DUPS_FIRST`, `HIST_FIND_NO_DUPS` | keep suggestions and `ctrl-r` from repeating themselves |
| `HIST_VERIFY` | expand `!!` and show it rather than running it blind |

### Sourcing rules that matter

- **Inside the `[[ -o interactive && -t 0 ]]` guard.** The plugin wraps `zle` widgets, which do
  not exist in `zsh -c`. Unguarded, it breaks every non-interactive zsh.
- **Last in that block**, after `fzf` and `zoxide` — it wraps the widget set as it finds it, and
  `fzf` rebinds `ctrl-r`.
- **Behind a file test** (`[[ -r ... ]]`), so an offline install degrades to no suggestions rather
  than an error on every shell start.
- **Pinned to a tag, never a branch.** This plugin runs on every keystroke of every shell; an
  unreviewed upstream change is not something to take automatically.
- `ZSH_AUTOSUGGEST_MANUAL_REBIND=1` — skips re-wrapping widgets on every prompt, the single
  biggest cost of the plugin on a slow NFS home dir.

Keys: `→` / `End` / `ctrl-space` accept the whole suggestion, `ctrl-→` takes one word.

### Verify it — needs a pty

The config is behind `-t 0`, so **`zsh -i -c` will report the plugin missing** and send you
debugging a non-problem. Allocate a pty:

```bash
script -qec 'zsh -i -c "
  (( \$+functions[_zsh_autosuggest_start] )) && echo LOADED || echo MISSING
  print -s \"aaa-old --one\"; print -s filler
  _zsh_autosuggest_strategy_history aaa; echo \"suggest:\$suggestion\"
"' /dev/null
```

Expect `LOADED` and `suggest:aaa-old --one`. **The newest history entry is deliberately never
suggested** — it is the command you just ran — so always test with a filler command after the one
you are matching, or you will read correct behaviour as a bug. (This cost a debugging round: with
two entries, whichever was newest appeared "broken.")

`bash tests/run_tests.sh` covers all of this in the `shell/autosuggest` group, including the
functional pty check.

---

## 3. Does Claude Code have its own autocomplete?

Yes, but **not** history-based ghost text like the shell. Verified against
`claude 2.1.265.776`:

| Surface | What it is | State here |
|---|---|---|
| `promptSuggestionEnabled` / `--prompt-suggestions` | a **model-predicted next prompt**, not a replay of your history. In print/SDK mode emits a `prompt_suggestion` message after each turn | unset = **on by default** |
| `@` mentions | file/path completion, overridable via the `fileSuggestion` settings key (a command that supplies candidates) | default |
| `/` | slash-command and skill completion | default |
| `!` | run a shell command inline, output lands in the conversation | default |
| `emojiCompletionEnabled` | `:name:` typeahead | unset = on |

So the closest analogue to zsh-autosuggestions is `promptSuggestionEnabled`, and it is already
active — nothing to install. There is no setting that ghost-completes your *previous prompts*;
use `--resume` / `-c` to recover past sessions instead. (Prompt-history recall via up-arrow in the
prompt box was **not verified** in this session.)

---

## 4. Order of operations for a fresh host

```bash
./install.sh                    # symlinks CLIs + hooks, clones the plugin, writes the zshrc block
exec zsh                        # pick up history config and autosuggestions
# then, by hand — install.sh cannot do these:
#  1. wire the 5 hooks into ~/.claude/settings.json (table in §1)
#  2. herdr: set [ui.toast] delivery = "terminal", then ctrl+b shift+R
#  3. iTerm2: Notifications style = Alerts, not Banners
bash tests/run_tests.sh         # shell/autosuggest + agent-notifs groups should be green
agent-notifs --history 5        # confirm delivery is landing somewhere real
```

**Do not hand-edit the `>>> agentic-workflow >>>` block in `~/.zshrc`.** `append_block` in
`install.sh` *replaces* it on every run, so edits there are silently reverted. Change the heredoc
in `install.sh` §4 instead, then `./install.sh --only shell`.

## 5. Native Windows (Git Bash) host

`install.sh` assumes macOS/Linux: zsh, tmux, `ln -s`. On Windows without Developer Mode,
`ln -s` fails (or silently copies), so do these instead. Verified 2026-10-26 on Windows 11,
Git 2.55, Python 3.13: `tests/run_tests.sh` 227/229, the two misses being the symlink case
and the AGENTS.md line budget.

| Need | Windows equivalent |
|---|---|
| Python 3 | `winget install --scope user Python.Python.3.13`, then a hardlink `python3.exe` next to `python.exe` (`mklink /H`). Without it `python3` hits the Microsoft Store stub. |
| UTF-8 file I/O | user env `PYTHONUTF8=1` - the default code page is cp1252 and `tokens` crashes on transcripts |
| LF scripts | `.gitattributes` forces `eol=lf`; Git for Windows defaults to `core.autocrlf=true`, and CRLF bash scripts die on `\r` |
| symlinks into `~/.claude` | **junctions** (no admin): `~/.claude/agent-harness` -> this repo, `~/.claude/skills/<name>` -> `claude/skills/<name>` |
| `~/.claude/CLAUDE.md` | a one-line file: `@~/.claude/agent-harness/claude/AGENTS.md` (an import, not a link) |
| CLIs on PATH | prepend `%USERPROFILE%\.claude\agent-harness\bin` to the user `Path` |
| Claude Code hooks | `python install/wire.py claude --settings "$(cygpath -w ~/.claude/settings.json)" --hooks "~/.claude/agent-harness/claude/hooks"` (the junction stands in for `~/.claude/hooks/*` file links; wire.py writes forward slashes, since bash reads `C:\Users` as `C:Users`). Keep `activity-unlogged.sh` on Stop by hand |
| review subagents | junction `~/.claude/agents` -> `claude/agents` |
| branch-sync on a second machine | after `git switch <your-branch>`: if `main` carries Synced-From trailers, `git config branchsync.personal <your-branch>` and `git config branchsync.base main`; if it has none yet (a freshly rewritten or published main), `branch-sync --init`, which adds no commit when the branches are in step and records where copying starts. Then `branch-sync --install-hook`. If `main` is published: `git remote add public <url>`, `git config branch.main.remote public`, `publish-check --install-hook --remote public` (the gate lives in each checkout's git config) |

Restart Claude Code afterwards: PATH and env changes only reach new processes. Skipped on
Windows: zsh/starship/tmux blocks, `agent-notify.sh` (needs herdr or tmux; the desktop app
already notifies), and `loop/tests` (fixtures need real symlinks - enable Developer Mode to run them).
