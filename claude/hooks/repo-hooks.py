#!/usr/bin/env python3
"""repo-hooks - run a code repo's own Claude Code hooks when a workspace session works in it.

A session started in the workspace loads the workspace's settings, not the repo's, so the
repo's own guardrails (format-and-check on every edit, command policies) would not run on
edits made in its checkout or worktrees. This hook forwards them. It reads the workspace
config (`harness.config.json` -> `repos.<name>`):

  "path":          the repo's main checkout
  "worktree_path": where its worktrees live, with {branch} (e.g. ~/wt/{branch}/repo);
                   "worktree_paths" lists other layouts the repo's command may hand back
  "hooks":         [{"event": "PostToolUse", "matcher": "Edit|Write", "script": ".claude/hooks/x.sh"}]

  repo-hooks.py PreToolUse|PostToolUse      (hook payload on stdin)

For Edit/Write/MultiEdit/NotebookEdit the target is the file; for Bash it is any repo or
worktree path the command names. Each matching script runs from that checkout's top level
with CLAUDE_PROJECT_DIR set to it, gets the same payload, and its exit 2 (block / feed back)
is passed on. Anything else (no config, no match, a hook crash) exits 0 and stays silent.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CONFIG = os.environ.get("HARNESS_CONFIG", os.path.join(os.path.dirname(ROOT), "harness.config.json"))


def expand(p):
    return os.path.realpath(os.path.expanduser(p)) if p else ""


def toplevel(path):
    d = path if os.path.isdir(path) else os.path.dirname(path)
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    try:
        return subprocess.check_output(["git", "-C", d, "rev-parse", "--show-toplevel"],
                                       stderr=subprocess.DEVNULL, timeout=10).decode().strip()
    except Exception:
        return ""


def targets(tool, tin, roots, cwd=""):
    """Checkouts this tool call touches: (repo config, checkout top level)."""
    if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        cands = [str(tin.get("file_path") or tin.get("notebook_path") or "")]
    elif tool == "Bash":
        cands = re.findall(r"(?:~|/)[^\s'\";|&()<>]+", str(tin.get("command") or "")) + ([cwd] if cwd else [])
    else:
        return []
    out = []
    for c in cands:
        p = expand(c)
        for repo, bases in roots:
            if any(p == b or p.startswith(b + os.sep) for b in bases):
                top = toplevel(p)
                if top and (repo, top) not in out:
                    out.append((repo, top))
    return out


def main(event):
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
        cfg = json.load(open(CONFIG))
    except Exception:
        return 0
    if not isinstance(payload, dict) or not isinstance(cfg, dict):
        return 0
    roots = []
    for r in (cfg.get("repos") or {}).values():
        if not isinstance(r, dict) or not r.get("hooks"):
            continue
        bases = [expand(r.get("path"))]
        for wt in [r.get("worktree_path")] + list(r.get("worktree_paths") or []):
            if "{branch}" in str(wt or ""):
                bases.append(expand(str(wt).split("{branch}")[0].rstrip("/")))
        roots.append((r, [b for b in bases if b]))
    tool = payload.get("tool_name") or ""
    tin = payload.get("tool_input") or {}
    for repo, top in targets(tool, tin, roots, str(payload.get("cwd") or "")):
        for h in repo.get("hooks") or []:
            if h.get("event") != event or not re.fullmatch(h.get("matcher") or ".*", tool):
                continue
            script = os.path.join(top, h.get("script") or "")
            if not os.path.isfile(script):
                continue
            env = dict(os.environ, CLAUDE_PROJECT_DIR=top)
            try:
                r = subprocess.run([script], input=raw, cwd=top, env=env, capture_output=True, text=True,
                                   timeout=int(h.get("timeout") or 170))
            except Exception as e:
                sys.stderr.write("[repo-hooks] %s did not run: %s\n" % (h.get("script"), e))
                continue
            if r.returncode == 2:
                sys.stderr.write(r.stderr or r.stdout)
                return 2
            if r.returncode != 0 and r.stderr:
                sys.stderr.write("[repo-hooks] %s: %s" % (h.get("script"), r.stderr[-2000:]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "PreToolUse"))
    except SystemExit:
        raise
    except Exception as e:
        sys.stderr.write("[repo-hooks] non-fatal: %s\n" % e)
        sys.exit(0)
