#!/usr/bin/env bash
# agentic-workflow installer. Idempotent, reversible, and it never overwrites your files.
#
#   ./install.sh              install everything
#   ./install.sh --dry-run    print what would change
#   ./install.sh --uninstall  remove symlinks, appended blocks, and the Claude Code / Pi wiring
#   ./install.sh --only memory,tmux,nvim,shell,starship,claude,pi,bin,activity
#   ./install.sh --workspace [DIR]   Claude Code + Pi wiring inside DIR only (default: the folder
#                                    holding this clone); nothing in $HOME is touched
#
# claude: links skills/hooks/reviewer agents and wires the context pack + workflow router into Claude
# Code's settings.json (edited in place, backed up once; see install/wire.py). pi: the same for Pi.
#
# Design rules:
#   - Symlink, don't copy, so `git pull` here updates your live config.
#   - Append between markers, never rewrite. Existing config above the marker is untouched.
#   - Back up anything real that is in the way, to <file>.pre-agentic-workflow.
set -euo pipefail

R="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DRY=0; UNINSTALL=0; ONLY=""; WS_MODE=0; WS=""
MARK_BEGIN="# >>> agentic-workflow >>>"
MARK_END="# <<< agentic-workflow <<<"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)   DRY=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    --only)      ONLY="${2:-}"; shift 2 ;;
    --workspace) WS_MODE=1
                 if [[ -n "${2:-}" && "${2}" != --* ]]; then WS="$2"; shift 2; else shift; fi ;;
    -h|--help)   sed -n '2,14p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "unknown arg: $1" >&2; exit 1 ;;
  esac
done

want() { [[ -z "$ONLY" ]] || [[ ",$ONLY," == *",$1,"* ]]; }
# Claude Code reads its config from $CLAUDE_CONFIG_DIR when set, so everything Claude goes there (2026-11-04)
CD="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"
CLAUDE_SETTINGS="$CD/settings.json"
PI_DIR="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}"
# --workspace (2026-11-04): for a setup where the harness must stay inside one folder ("never link into
# ~/.claude without asking"). Claude Code reads <ws>/.claude and Pi reads <ws>/.pi for sessions started
# in that folder, so only the agent wiring can be workspace-scoped; the shell/editor/PATH parts live in
# $HOME by nature and are refused rather than silently installed globally.
if (( WS_MODE )); then
  WS="${WS:-$R/..}"
  [[ -d "$WS" ]] || { echo "--workspace: $WS is not a directory" >&2; exit 1; }
  WS="$(cd "$WS" && pwd -P)"
  # paths reach eval'd single-quoted commands (run/link): a quote in the folder name would break out
  [[ "$WS" == *\'* ]] && { echo "--workspace: a folder name with a ' in it is not supported: $WS" >&2; exit 1; }
  # a clone kept directly in $HOME would make $HOME the workspace: <ws>/.claude IS ~/.claude
  [[ "$WS" == "$(cd "$HOME" && pwd -P)" ]] && { echo "--workspace: $WS is your home folder, so this would be a global install; name another folder (--workspace DIR) or install without --workspace" >&2; exit 1; }
  ONLY="${ONLY:-claude,pi}"
  for p in ${ONLY//,/ }; do
    case "$p" in claude|pi|activity) ;;
      *) echo "--workspace: '$p' installs into \$HOME; drop it from --only, or install without --workspace" >&2; exit 1 ;;
    esac
  done
  CD="$WS/.claude"; CLAUDE_SETTINGS="$CD/settings.json"; PI_DIR="$WS/.pi"
fi
WIRE_FAILED=0
# install/wire.py, indented; its exit code survives (a failed wiring must not look like success)
wire() {
  local out rc dry=()
  (( DRY )) && dry=(--dry-run)
  out="$(python3 "$R/install/wire.py" "$@" "${dry[@]+"${dry[@]}"}" 2>&1)"; rc=$?
  [[ -n "$out" ]] && printf '%s\n' "$out" | sed 's/^/  /'
  (( rc == 0 )) || WIRE_FAILED=1
  return $rc
}
say()  { printf '  %s\n' "$*"; }
run()  { if (( DRY )); then say "would: $*"; else eval "$@"; fi; }

backup() {
  local f="$1"
  [[ -e "$f" && ! -L "$f" ]] || return 0
  [[ -e "$f.pre-agentic-workflow" ]] && return 0
  run "cp -a '$f' '$f.pre-agentic-workflow'"
  say "backed up $f -> $f.pre-agentic-workflow"
}

link() {
  local src="$1" dst="$2"
  run "mkdir -p '$(dirname "$dst")'"
  if [[ -L "$dst" ]]; then
    [[ "$(readlink "$dst")" == "$src" ]] && { say "ok   $dst"; return 0; }
    run "rm '$dst'"
  elif [[ -e "$dst" ]]; then
    backup "$dst"; run "rm -rf '$dst'"
  fi
  run "ln -s '$src' '$dst'"
  say "link $dst -> $src"
}

# Append a block between markers. Replaces an existing block rather than duplicating it.
append_block() {
  local target="$1" content_file="$2"
  run "mkdir -p '$(dirname "$target")'"
  [[ -e "$target" ]] || run "touch '$target'"
  if grep -qF "$MARK_BEGIN" "$target" 2>/dev/null; then
    if (( DRY )); then say "would: refresh block in $target"; return 0; fi
    python3 - "$target" "$content_file" "$MARK_BEGIN" "$MARK_END" <<'PY'
import io, sys
t, c, b, e = sys.argv[1:5]
src = io.open(t, encoding='utf-8').read()
new = io.open(c, encoding='utf-8').read()
pre, rest = src.split(b, 1)
_old, post = rest.split(e, 1)
io.open(t, 'w', encoding='utf-8').write(pre + b + "\n" + new + e + post)
PY
    say "refreshed block in $target"
  else
    backup "$target"
    if (( DRY )); then say "would: append block to $target"; return 0; fi
    { echo ""; echo "$MARK_BEGIN"; cat "$content_file"; echo "$MARK_END"; } >> "$target"
    say "appended block to $target"
  fi
}

remove_block() {
  local target="$1"
  [[ -f "$target" ]] || return 0
  grep -qF "$MARK_BEGIN" "$target" 2>/dev/null || return 0
  if (( DRY )); then say "would: remove block from $target"; return 0; fi
  python3 - "$target" "$MARK_BEGIN" "$MARK_END" <<'PY'
import io, sys
t, b, e = sys.argv[1:4]
src = io.open(t, encoding='utf-8').read()
pre, rest = src.split(b, 1)
_old, post = rest.split(e, 1)
io.open(t, 'w', encoding='utf-8').write(pre.rstrip() + "\n" + post.lstrip("\n"))
PY
  say "removed block from $target"
}

# ───────────────────────────── uninstall ─────────────────────────────
if (( UNINSTALL )); then
  echo "uninstalling agentic-workflow"
  # the memory, nvim and starship links: global installs only (a workspace install never makes them,
  # and must not remove a global install's links or a project's own .claude/CLAUDE.md)
  if (( ! WS_MODE )); then
    for l in "$CD/AGENTS.md" "$CD/CLAUDE.md" ~/.config/nvim/init.lua \
             ~/.config/starship.toml; do
      [[ -L "$l" ]] && { run "rm '$l'"; say "unlink $l"; }
    done
  fi
  for s in "$R"/claude/skills/*/; do
    n="$(basename "$s")"; [[ -L "$CD/skills/$n" ]] && run "rm '$CD/skills/$n'"
  done
  for h in "$R"/claude/hooks/*; do
    n="$(basename "$h")"; [[ -L "$CD/hooks/$n" ]] && run "rm '$CD/hooks/$n'"
  done
  for f in "$R"/claude/agents/*.md "$R"/pi/agents/*.md; do
    n="$(basename "$f")"
    for d in "$CD/agents" "$PI_DIR/agents"; do
      [[ -L "$d/$n" && "$(readlink "$d/$n")" == "$R/"* ]] && { run "rm '$d/$n'"; say "unlink $d/$n"; }
    done
  done
  # only the harness's own hook entries go; other tools' hooks and settings stay
  [[ -e "$CLAUDE_SETTINGS" ]] && { wire claude --settings "$CLAUDE_SETTINGS" --hooks "$CD/hooks" --remove || true; }
  [[ -d "$PI_DIR/extensions" ]] && { wire pi --ext-dir "$PI_DIR/extensions" --root "$R" --remove || true; }
  if (( ! WS_MODE )); then
    remove_block ~/.zshrc
    remove_block ~/.tmux.conf
  fi
  if (( WIRE_FAILED )); then
    echo "INCOMPLETE: the Claude Code or Pi wiring could not be removed (see REFUSED above); the rest was." >&2
    exit 3
  fi
  echo "done. Backups (*.pre-agentic-workflow) were left in place."
  exit 0
fi

echo "agentic-workflow -> installing from $R"
(( WS_MODE )) && echo "(workspace mode: $WS/.claude and $WS/.pi only; \$HOME is not touched)"
(( DRY )) && echo "(dry run — nothing will change)"

# ───────────────────────────── 1. global memory ─────────────────────────────
if want memory; then
  echo "[memory] global agent instructions"
  link "$R/claude/AGENTS.md" "$CD/AGENTS.md"
  # CLAUDE.md -> AGENTS.md so one file serves both conventions.
  if [[ -L "$CD/CLAUDE.md" || ! -e "$CD/CLAUDE.md" ]]; then
    run "ln -sfn AGENTS.md '$CD/CLAUDE.md'"
    say "link $CD/CLAUDE.md -> AGENTS.md"
  else
    backup "$CD/CLAUDE.md"
    say "NOTE: $CD/CLAUDE.md exists and is a real file; backed up but left alone."
    say "      Merge it into $R/claude/AGENTS.md, then re-run."
  fi
fi

# ───────────────────────────── 2. skills ─────────────────────────────
if want claude; then
  echo "[skills] personal skills"
  for s in "$R"/claude/skills/*/; do
    n="$(basename "$s")"
    link "${s%/}" "$CD/skills/$n"
  done
fi

# ───────────────────────────── 2b. hooks ─────────────────────────────
# Symlinked, not copied, so edits in the repo take effect immediately.
# The context pack (SessionStart) and the workflow router (UserPromptSubmit) are wired into settings.json
# by install/wire.py: an existing file holds credentials/model config and other tools' hooks, so it is
# edited, not replaced (parsed, backed up once, only harness entries swapped, atomic write; invalid JSON
# is refused untouched). The notification hooks are still wired by hand: docs/ARCHITECTURE.md 4.6.
if want claude; then
  echo "[hooks] agent lifecycle hooks"
  for h in "$R"/claude/hooks/*; do
    [[ -e "$h" ]] || continue
    link "$h" "$CD/hooks/$(basename "$h")"
  done
  # A linked-but-unwired hook is inert, which is how new agents ended up re-reading the harness by hand.
  wire claude --settings "$CLAUDE_SETTINGS" --hooks "$CD/hooks" \
    || say "NOTE: Claude Code settings were not changed (see above); fix it and re-run ./install.sh --only claude"
fi

# ───────────────────────────── 2c. reviewer agents ─────────────────────────────
# Workflows dispatch the review-* agents by name (judge, second opinion, pr-review verify, the T3 process
# audit). Without them a review runs as a general agent that can edit files (2026-11-04: the installer
# linked skills and hooks but never these). Claude Code reads <config>/agents; Pi reads <pi dir>/agents and
# needs its own copies (exact lowercase tool names), generated by bin/pi-agents.
if want claude; then
  echo "[agents] Claude Code reviewer agents"
  for f in "$R"/claude/agents/*.md; do
    [[ -e "$f" ]] && link "$f" "$CD/agents/$(basename "$f")"
  done
fi

# ───────────────────────────── 2b. Pi ─────────────────────────────
# Pi runs no Claude Code hooks; its extension (pi/harness-context.ts) injects the same context pack and
# runs the router on every prompt. A one-line shim in Pi's extensions dir loads it from this clone.
if want pi; then
  echo "[pi] context pack + workflow router extension"
  if [[ -d "$PI_DIR" ]] || (( WS_MODE )); then
    wire pi --ext-dir "$PI_DIR/extensions" --root "$R" \
      || say "NOTE: Pi was not wired (see above); fix it and re-run ./install.sh --only pi"
    (( WS_MODE )) && say "NOTE: Pi loads project extensions only after you trust the folder (Pi asks at session start)"
    for f in "$R"/pi/agents/*.md; do
      [[ -e "$f" ]] && link "$f" "$PI_DIR/agents/$(basename "$f")"
    done
  else
    say "skip: Pi not found at $PI_DIR (install Pi, then ./install.sh --only pi)"
  fi
fi

# ───────────────────────────── 3. bin on PATH ─────────────────────────────
if want bin; then
  echo "[bin] CLIs"
  run "mkdir -p '$HOME/.local/bin'"
  for f in "$R"/bin/*; do
    [[ -f "$f" ]] || continue
    run "chmod +x '$f'"
    link "$f" "$HOME/.local/bin/$(basename "$f")"
  done
fi

# ─────────────────────── 4. shell ───────────────────────
# zsh-autosuggestions is the only third-party clone this installer makes. Pinned to
# a tag, not a branch: it wraps zle widgets, so an unreviewed upstream change lands
# in every keystroke of every shell. Offline is not an error - the zshrc block tests
# for the file before sourcing it, so a missing clone degrades to no suggestions.
if want shell; then
  ZAS_DIR="$HOME/.zsh/zsh-autosuggestions"
  ZAS_TAG="v0.7.1"
  echo "[shell] inline autosuggestions ($ZAS_TAG)"
  if [[ -r "$ZAS_DIR/zsh-autosuggestions.zsh" ]]; then
    have="$(git -C "$ZAS_DIR" describe --tags 2>/dev/null || echo unknown)"
    if [[ "$have" == "$ZAS_TAG" ]]; then
      say "ok   $ZAS_DIR ($have)"
    else
      say "note $ZAS_DIR is at $have, wanted $ZAS_TAG — remove it and re-run to repin"
    fi
  elif (( DRY )); then
    say "would: clone zsh-autosuggestions $ZAS_TAG -> $ZAS_DIR"
  else
    run "mkdir -p '$HOME/.zsh'"
    if git clone -q --depth 1 --branch "$ZAS_TAG" \
         https://github.com/zsh-users/zsh-autosuggestions.git "$ZAS_DIR" 2>/dev/null; then
      say "cloned zsh-autosuggestions $ZAS_TAG"
    else
      say "SKIP zsh-autosuggestions: clone failed (offline?). Suggestions stay off."
      say "     Retry: git clone --depth 1 -b $ZAS_TAG https://github.com/zsh-users/zsh-autosuggestions.git $ZAS_DIR"
    fi
  fi

  echo "[shell] zsh additions"
  tmp="$(mktemp)"
  cat > "$tmp" <<'ZSH'
# agentic-workflow: PATH, tool init, and shell helpers.

# --- Always safe: PATH and env, needed by scripts and non-interactive shells ---
export PATH="$HOME/.local/bin:$PATH"
if command -v fzf >/dev/null; then
  export FZF_DEFAULT_OPTS='--height 45% --layout=reverse --border --info=inline'
  command -v fd >/dev/null && export FZF_DEFAULT_COMMAND='fd --type f --hidden --exclude .git'
fi

# --- Persistent shell history ------------------------------------------------
# This box shipped with NO history: HISTFILE unset and SAVEHIST=0, so nothing
# survived closing a pane and ctrl-r only ever saw the current session. Inline
# autosuggestions read this list, so without it suggestions are silently empty.
HISTFILE="$HOME/.zsh_history"
HISTSIZE=100000          # kept in memory
SAVEHIST=100000          # kept on disk
setopt EXTENDED_HISTORY       # record timestamp + duration per entry
setopt APPEND_HISTORY         # add to the file, never truncate it
setopt INC_APPEND_HISTORY     # write as each command runs: panes get killed abruptly
setopt SHARE_HISTORY          # every pane sees commands from every other pane, so a
                              # fresh pane is useful immediately across many agents.
                              # Cost: up-arrow can surface another pane's command.
                              # Comment out this one line for per-pane up-arrow.
setopt HIST_IGNORE_SPACE      # a leading space keeps a command OUT of history -
                              # use it for anything carrying a token or password
setopt HIST_IGNORE_ALL_DUPS   # keep only the newest copy of a repeated command
setopt HIST_EXPIRE_DUPS_FIRST # when trimming, drop duplicates before unique ones
setopt HIST_FIND_NO_DUPS      # ctrl-r walks distinct matches
setopt HIST_REDUCE_BLANKS     # normalize whitespace before storing
setopt HIST_VERIFY            # expand !! and show it, do not run it blind
setopt HIST_NO_STORE          # do not record `history` / `fc` invocations itself

# --- Interactive only: prompts, completions and keybindings need zle/compdef, ---
# --- which do not exist in `zsh -c` or `zsh -i -c`. Guarding keeps those quiet. ---
if [[ -o interactive && -t 0 ]]; then
  autoload -Uz compinit 2>/dev/null && compinit -C 2>/dev/null || true

  # two-line prompt: repo + branch + dirty state at a glance
  command -v starship >/dev/null && eval "$(starship init zsh)"
  # `z <partial>` jumps to a frecent directory
  command -v zoxide   >/dev/null && eval "$(zoxide init zsh)"
  # ctrl-r history, ctrl-t files, alt-c cd
  command -v fzf      >/dev/null && { eval "$(fzf --zsh 2>/dev/null)" 2>/dev/null || true; }

  # --- inline autosuggestions: greys out the rest of the command as you type ---
  # Sourced last in this block: it wraps zle widgets, so it must see the final set
  # (fzf rebinds ctrl-r, zoxide adds its own). Strategy order matters - `history`
  # replays what you actually ran; `completion` only fills in when history is dry.
  # MANUAL_REBIND skips re-wrapping widgets on every prompt, the single biggest
  # cost of this plugin on a slow NFS home dir.
  if [[ -r ~/.zsh/zsh-autosuggestions/zsh-autosuggestions.zsh ]]; then
    ZSH_AUTOSUGGEST_STRATEGY=(history completion)
    ZSH_AUTOSUGGEST_MANUAL_REBIND=1
    ZSH_AUTOSUGGEST_BUFFER_MAX_SIZE=25
    ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=8'
    source ~/.zsh/zsh-autosuggestions/zsh-autosuggestions.zsh
    # ctrl-space accepts the whole suggestion; -> and End already do too.
    # ctrl-right takes one word, for when the tail of the suggestion is wrong.
    bindkey '^ '      autosuggest-accept
    bindkey '^[[1;5C' forward-word
  fi
fi

# nicer defaults when the tool is present. Deliberately NOT shadowing `cat` — pasted
# commands and scripts should behave exactly as written.
command -v bat  >/dev/null && alias bcat='bat --paging=never --style=plain'
command -v nvim >/dev/null && { alias vim=nvim; export EDITOR=nvim VISUAL=nvim; }
command -v lazygit >/dev/null && alias lg=lazygit

# wt prints a path; this is the version that actually changes your directory.
wtcd() { local p; p="$(wt "$@")" && cd "$p"; }

# One-key situational awareness across every repo in the workspace.
alias gs='git-summary'
alias gsd='git-summary --dirty'

# Claude Code: skip permission prompts for a throwaway/experimental session only.
alias claude-yolo='claude --dangerously-skip-permissions'
ZSH
  append_block "$HOME/.zshrc" "$tmp"
  rm -f "$tmp"
fi

# ───────────────────────────── 5. starship ─────────────────────────────
if want starship; then
  echo "[starship] prompt config"
  link "$R/config/starship.toml" "$HOME/.config/starship.toml"
fi

# ───────────────────────────── 6. tmux ─────────────────────────────
if want tmux; then
  echo "[tmux] session persistence + agent visibility"
  if [[ ! -d "$HOME/.tmux/plugins/tpm" ]]; then
    run "git clone -q https://github.com/tmux-plugins/tpm '$HOME/.tmux/plugins/tpm'"
    say "cloned tpm"
  else
    say "ok   tpm already present"
  fi
  append_block "$HOME/.tmux.conf" "$R/config/tmux.conf.append"
  say "NOTE: run 'tmux source ~/.tmux.conf' then prefix+I (Ctrl-a Shift-i) to install plugins"
fi

# ───────────────────────────── 7. nvim ─────────────────────────────
if want nvim; then
  echo "[nvim] editor config"
  link "$R/config/nvim/init.lua" "$HOME/.config/nvim/init.lua"
  # relative line numbers in plain vim too, since it is what is installed by default
  tmp="$(mktemp)"
  printf 'set number relativenumber\nset ignorecase smartcase incsearch hlsearch\nset scrolloff=8\n' > "$tmp"
  append_block "$HOME/.vimrc" "$tmp"
  rm -f "$tmp"
fi

# ───────────────────────────── 8. activity ─────────────────────────────
# The log is repo-local (activity/ is committed), so nothing is symlinked into $HOME here.
# This just makes sure a fresh clone has the directories and a readable entry point.
if want activity; then
  echo "[activity] project memory"
  for d in activity activity/learnings activity/daily activity/archive; do
    run "mkdir -p '$R/$d'"
  done
  if [[ -x "$R/bin/activity" ]] && (( ! DRY )); then
    "$R/bin/activity" views >/dev/null 2>&1 && say "regenerated ACTIVITY.md views" || true
  fi
  say "catch up with: activity catchup --full"
fi

# ───────────────────────────── verify ─────────────────────────────
echo
echo "verify"
if (( DRY )); then
  echo "  (dry run — skipped)"
else
  if (( WS_MODE )); then
    say "CLIs: not on PATH in workspace mode; run them as $R/bin/<name>"
  else
    ok=0; miss=0
    for c in tokens agent-doctor git-summary wt plan-render agent-notifs; do
      if [[ -x "$HOME/.local/bin/$c" ]]; then ok=$((ok+1)); else say "MISSING $c"; miss=$((miss+1)); fi
    done
    say "$ok/6 CLIs linked"
    [[ -L "$CD/AGENTS.md" ]] && say "global memory: linked" || say "global memory: NOT linked"
  fi
  a=$(find "$CD/agents" -maxdepth 1 -type l -name 'review-*.md' 2>/dev/null | wc -l | tr -d ' ')
  say "$a Claude Code reviewer agent(s) linked"
  if [[ -d "$PI_DIR" ]]; then
    a=$(find "$PI_DIR/agents" -maxdepth 1 -type l -name 'review-*.md' 2>/dev/null | wc -l | tr -d ' ')
    say "$a Pi reviewer agent(s) linked"
  fi
  n=$(find "$CD/skills" -maxdepth 1 -type l 2>/dev/null | wc -l | tr -d ' ')
  say "$n skill(s) linked"
  h=$(find "$CD/hooks" -maxdepth 1 -type l 2>/dev/null | wc -l | tr -d ' ')
  say "$h hook(s) linked"
  if grep -q 'context-pack.sh 1 ' "$CLAUDE_SETTINGS" 2>/dev/null; then say "Claude Code: context pack + router wired"
  else say "Claude Code: context pack NOT wired (./install.sh --only claude)"; fi
  if [[ -d "$PI_DIR" ]]; then
    grep -q 'pi/harness-context.ts' "$PI_DIR/extensions/harness-context.ts" 2>/dev/null \
      && say "Pi: extension wired" || say "Pi: extension NOT wired (./install.sh --only pi)"
  fi
  # A linked hook that settings.json never references is inert - say so plainly.
  if [[ -L "$CD/hooks/agent-notify.sh" ]] \
     && ! grep -q 'agent-notify.sh' "$CLAUDE_SETTINGS" 2>/dev/null; then
    say "NOTE: agent-notify.sh is linked but not referenced in settings.json — it will never fire."
    say "      See docs/ARCHITECTURE.md 4.6 for the hook JSON."
  fi
fi

if (( WS_MODE )); then
  cat <<EOF

next
  1. start Claude Code or Pi from $WS (the wiring applies to sessions started there)
  2. $R/bin/context-pack --stats     what every session there will be told
  3. ./install.sh --workspace $(printf '%q' "$WS") --uninstall   clean revert
EOF
else cat <<'EOF'

next
  1. exec zsh                       reload the shell (PATH, starship, fzf, zoxide)
  2. tmux source ~/.tmux.conf       then prefix+I to install resurrect/continuum
  3. agent-doctor                   confirm no conflicts were introduced
  4. tokens --days 30               your token baseline, before optimizing anything
  5. ./install.sh --uninstall       clean revert if you want out
EOF
fi

# A wiring that failed (invalid settings.json, a foreign Pi extension in the way) is the one thing the
# harness exists to deliver, so it ends the install non-zero instead of looking like success.
if (( WIRE_FAILED )); then
  echo "INCOMPLETE: Claude Code or Pi wiring was refused (see REFUSED above); nothing else was affected." >&2
  exit 3
fi
