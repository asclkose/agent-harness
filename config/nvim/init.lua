-- agentic-workflow Neovim config
-- Optimized for the two things you actually do in an editor next to an agent:
-- read/scroll/search large output, and jump precisely to a line to edit it.
-- Zero plugins by default so it works immediately anywhere; plugin block at the end
-- installs itself only if you opt in with NVIM_PLUGINS=1.

local o, g, map = vim.opt, vim.g, vim.keymap.set
g.mapleader = ' '
g.maplocalleader = ' '

-- ── Line numbers: relative + absolute, so `11k` / `7j` jumps are trivial ────
o.number = true
o.relativenumber = true
o.signcolumn = 'yes'
o.cursorline = true

-- ── Scrolling and reading long output ──────────────────────────────────────
o.scrolloff = 8            -- keep context around the cursor
o.sidescrolloff = 8
o.wrap = false             -- long log lines stay on one line
o.linebreak = true
o.lazyredraw = false       -- keep responsive during macros but not janky
o.termguicolors = true
o.mouse = 'a'              -- scroll wheel works, splits draggable
o.confirm = true           -- prompt instead of failing on unsaved quit

-- ── Search: fast, case-smart, incremental, no highlight left behind ────────
o.ignorecase = true
o.smartcase = true
o.incsearch = true
o.hlsearch = true
o.inccommand = 'nosplit'   -- live preview of :s///
map('n', '<Esc>', '<cmd>nohlsearch<CR>', { desc = 'clear search highlight' })
map('n', 'n', 'nzzzv', { desc = 'next match, centered' })
map('n', 'N', 'Nzzzv', { desc = 'prev match, centered' })
map('n', '<C-d>', '<C-d>zz')
map('n', '<C-u>', '<C-u>zz')

-- ── Indentation ────────────────────────────────────────────────────────────
o.expandtab = true
o.shiftwidth = 2
o.tabstop = 2
o.softtabstop = 2
o.smartindent = true
o.breakindent = true

-- ── Files: no swap clutter, persistent undo, reload on external change ─────
o.swapfile = false
o.backup = false
o.undofile = true
o.undolevels = 10000
o.autoread = true
o.updatetime = 250
o.timeoutlen = 400
vim.api.nvim_create_autocmd({ 'FocusGained', 'BufEnter', 'CursorHold' }, {
  pattern = '*',
  command = 'silent! checktime',
  desc = 'pick up edits an agent made on disk',
})

-- ── Splits open where you expect ───────────────────────────────────────────
o.splitright = true
o.splitbelow = true
map('n', '<C-h>', '<C-w>h'); map('n', '<C-j>', '<C-w>j')
map('n', '<C-k>', '<C-w>k'); map('n', '<C-l>', '<C-w>l')

-- ── Clipboard: yank to system clipboard via leader, not by default ─────────
map({ 'n', 'v' }, '<leader>y', '"+y', { desc = 'yank to system clipboard' })
map({ 'n', 'v' }, '<leader>p', '"+p', { desc = 'paste from system clipboard' })
map('x', '<leader>P', '"_dP', { desc = 'paste over without clobbering register' })

-- ── Search and find, the two bindings you use constantly ───────────────────
-- <leader>s = grep the codebase, <leader>f = fuzzy-find a file.
-- Uses ripgrep + fzf if present (both installed by install.sh), else falls back
-- to builtins so the binding never just fails.
if vim.fn.executable('rg') == 1 then
  o.grepprg = 'rg --vimgrep --smart-case --hidden --glob=!.git'
  o.grepformat = '%f:%l:%c:%m'
end

map('n', '<leader>s', function()
  local q = vim.fn.input('grep: ')
  if q ~= '' then
    vim.cmd('silent grep! ' .. vim.fn.shellescape(q))
    vim.cmd('copen')
  end
end, { desc = 'grep codebase -> quickfix' })

map('n', '<leader>f', function()
  if vim.fn.executable('fzf') == 1 then
    local src = vim.fn.executable('fd') == 1
      and 'fd --type f --hidden --exclude .git'
      or "find . -type f -not -path '*/.git/*'"
    local out = vim.fn.system(src .. ' | fzf --height=100% --border')
    local pick = vim.split(out, '\n')[1]
    if pick and pick ~= '' then vim.cmd('edit ' .. vim.fn.fnameescape(pick)) end
  else
    vim.cmd('edit .')
  end
end, { desc = 'fuzzy find file' })

map('n', '<leader>b', '<cmd>ls<CR>:b ', { desc = 'list/switch buffer' })
map('n', '<leader>e', '<cmd>Explore<CR>', { desc = 'file browser' })
map('n', ']q', '<cmd>cnext<CR>zz'); map('n', '[q', '<cmd>cprev<CR>zz')

-- ── Quickfix from a build/test log an agent left behind ────────────────────
vim.api.nvim_create_user_command('Log', function(a)
  vim.cmd('cgetfile ' .. (a.args ~= '' and a.args or 'build.log'))
  vim.cmd('copen')
end, { nargs = '?', complete = 'file', desc = 'load a log file into quickfix' })

-- ── Highlight what you just yanked, so you can see it landed ──────────────
vim.api.nvim_create_autocmd('TextYankPost', {
  callback = function() vim.highlight.on_yank({ timeout = 150 }) end,
})

-- ── Netrw: make the builtin file browser tolerable ────────────────────────
g.netrw_banner = 0
g.netrw_liststyle = 3
g.netrw_winsize = 25

-- ── Optional plugins: opt in with NVIM_PLUGINS=1 ──────────────────────────
if vim.env.NVIM_PLUGINS == '1' then
  local lazypath = vim.fn.stdpath('data') .. '/lazy/lazy.nvim'
  if not vim.uv.fs_stat(lazypath) then
    vim.fn.system({ 'git', 'clone', '--filter=blob:none', '--branch=stable',
      'https://github.com/folke/lazy.nvim.git', lazypath })
  end
  vim.opt.rtp:prepend(lazypath)
  require('lazy').setup({
    { 'nvim-telescope/telescope.nvim', dependencies = { 'nvim-lua/plenary.nvim' },
      keys = {
        { '<leader>f', '<cmd>Telescope find_files<CR>' },
        { '<leader>s', '<cmd>Telescope live_grep<CR>' },
        { '<leader>/', '<cmd>Telescope current_buffer_fuzzy_find<CR>' },
      } },
    { 'nvim-treesitter/nvim-treesitter', build = ':TSUpdate',
      opts = { highlight = { enable = true }, indent = { enable = true } },
      config = function(_, opts) require('nvim-treesitter.configs').setup(opts) end },
    { 'lewis6991/gitsigns.nvim', opts = {} },
    { 'folke/tokyonight.nvim', priority = 1000,
      config = function() vim.cmd.colorscheme('tokyonight-night') end },
  }, { checker = { enabled = false } })
end
