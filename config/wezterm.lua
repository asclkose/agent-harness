-- agentic-workflow WezTerm config
--
-- IMPORTANT: this file belongs on your LOCAL machine (~/.config/wezterm/wezterm.lua
-- or ~/.wezterm.lua), NOT on the remote dev host. WezTerm is the terminal emulator you
-- run locally; tmux/herdr/nvim run on the remote box.
--
-- The reason to use WezTerm over a native terminal: the config is a Lua *script*, so it
-- can hold conditional logic (per-OS, per-host, per-workspace), and it hot-reloads the
-- instant you save. Identical behavior on macOS, Linux and Windows.

local wezterm = require 'wezterm'
local act = wezterm.action
local config = wezterm.config_builder()

-- ── Where you SSH to. Edit these two lines and the rest follows. ───────────
local REMOTE_HOST = 'dev'            -- an entry in your ~/.ssh/config
local REMOTE_CMD  = 'herdr'          -- or: tmux new -A -s main

-- ── Appearance ────────────────────────────────────────────────────────────
config.color_scheme = 'tokyonight_night'
config.font = wezterm.font_with_fallback {
  'JetBrains Mono', 'FiraCode Nerd Font', 'Menlo', 'Consolas',
}
config.font_size = 13.0
config.line_height = 1.05
config.window_decorations = 'RESIZE'
config.window_padding = { left = 8, right = 8, top = 6, bottom = 0 }
config.scrollback_lines = 50000
config.enable_scroll_bar = false
config.audible_bell = 'Disabled'

-- tmux/herdr own the tabs, so hide WezTerm's unless you're running locally.
config.hide_tab_bar_if_only_one_tab = true
config.use_fancy_tab_bar = false
config.tab_bar_at_bottom = true

-- ── Per-OS conditional logic: the reason the config is a script ────────────
local is_mac = wezterm.target_triple:find('darwin') ~= nil
local is_win = wezterm.target_triple:find('windows') ~= nil
if is_mac then
  config.font_size = 14.0
  config.macos_window_background_blur = 20
elseif is_win then
  config.default_prog = { 'pwsh.exe', '-NoLogo' }
  config.font_size = 11.0
end

-- ── Multiplexer domains: one keypress to a persistent remote session ──────
config.ssh_domains = {
  { name = REMOTE_HOST, remote_address = REMOTE_HOST, multiplexing = 'None' },
}

-- ── Keys ──────────────────────────────────────────────────────────────────
-- CMD on mac, CTRL+SHIFT elsewhere. Deliberately few: tmux/herdr handle panes,
-- so WezTerm only needs "get me to the remote" and "search/copy locally".
local mod = is_mac and 'CMD' or 'CTRL|SHIFT'
config.keys = {
  -- Attach to the remote agent session in a new tab.
  { key = 'd', mods = mod, action = act.SpawnCommandInNewTab {
      args = { 'ssh', '-t', REMOTE_HOST, REMOTE_CMD },
      domain = 'DefaultDomain',
  } },
  -- Local splits, for when you are not on the remote box.
  { key = '\\', mods = mod, action = act.SplitHorizontal { domain = 'CurrentPaneDomain' } },
  { key = '-',  mods = mod, action = act.SplitVertical   { domain = 'CurrentPaneDomain' } },
  -- Scrollback search and copy mode: the reason to keep a big scrollback.
  { key = 'f', mods = mod, action = act.Search { CaseInSensitiveString = '' } },
  { key = 'x', mods = mod, action = act.ActivateCopyMode },
  -- Quickly clear a pane full of agent output.
  { key = 'k', mods = mod, action = act.Multiple {
      act.ClearScrollback 'ScrollbackAndViewport', act.SendKey { key = 'L', mods = 'CTRL' },
  } },
  -- Font size, because you will read a lot of logs.
  { key = '=', mods = mod, action = act.IncreaseFontSize },
  { key = '_', mods = mod, action = act.DecreaseFontSize },
  { key = '0', mods = mod, action = act.ResetFontSize },
}

-- vi keys in copy mode, to match tmux and nvim.
config.key_tables = {
  copy_mode = wezterm.gui.default_key_tables().copy_mode,
}

-- ── Launcher entries: pick a host from a menu instead of typing ssh ───────
config.launch_menu = {
  { label = 'remote: agent session', args = { 'ssh', '-t', REMOTE_HOST, REMOTE_CMD } },
  { label = 'remote: plain shell',   args = { 'ssh', REMOTE_HOST } },
  { label = 'local shell',           args = { os.getenv('SHELL') or '/bin/zsh' } },
}

-- ── Title shows host + cwd, so many windows stay distinguishable ─────────
wezterm.on('format-window-title', function(tab, pane)
  local title = tab.active_pane.title or ''
  local d = tab.active_pane.domain_name
  if d and d ~= 'local' then return d .. ' — ' .. title end
  return title
end)

-- Hot-reload confirmation: you will see this fire the moment you save.
wezterm.on('window-config-reloaded', function(window)
  window:toast_notification('wezterm', 'config reloaded', nil, 1200)
end)

return config
