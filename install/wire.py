#!/usr/bin/env python3
"""Wire the harness into Claude Code and Pi, for install.sh (2026-11-04).

  wire.py claude --settings <settings.json> --hooks <dir> [--dry-run] [--remove]
  wire.py pi     --ext-dir <pi extensions dir> --root <harness root> [--dry-run] [--remove]

claude: adds the context pack (14 SessionStart parts: Claude Code caps each hook's output at 10,000
characters), the workflow router and the mid-session change notice (UserPromptSubmit). An existing
settings.json also holds credentials, model choice and other tools' hooks, so it is edited, never
replaced: parsed (invalid JSON is refused untouched), backed up once to *.pre-agentic-workflow, every
earlier harness hook entry (any path) swapped for the current set, written atomically. Running it twice
changes nothing. --remove takes the harness entries out and leaves everything else.

pi: writes a one-line extension that loads <root>/pi/harness-context.ts (context pack + router).

Exit: 0 done or already done · 1 usage · 3 refused (invalid settings JSON, foreign file in the way)
"""
import argparse
import json
import os
import sys

PARTS = 14
# Scripts whose hook entries belong to the harness, under any path (older installs used other paths;
# harness-brief.sh and activity-catchup.sh are what the context pack replaced: running both would
# inject the same context twice).
OURS = ("context-pack.sh", "workflow-router.sh", "harness-brief.sh", "activity-catchup.sh")
SHIM_MARK = "pi/harness-context.ts"


def is_ours(cmd):
    if not isinstance(cmd, str):
        return False
    c = cmd.replace("\\", "/")   # a native-Windows install writes backslash paths
    return any(("/" + s) in c or c.startswith(s) for s in OURS)


def wanted(hooks_dir):
    # The commands run through bash, where an unquoted backslash is an escape: expanduser on native
    # Windows yields C:\Users\me/.claude/..., which bash reads as C:Usersme/.claude/... (2026-11-04)
    hooks_dir = hooks_dir.replace("\\", "/")
    q = hooks_dir if " " not in hooks_dir else '"%s"' % hooks_dir
    cp = "bash %s/context-pack.sh" % q
    return {
        "SessionStart": ["%s %d %d" % (cp, i, PARTS) for i in range(1, PARTS + 1)],
        "UserPromptSubmit": ["bash %s/workflow-router.sh" % q, "%s changed" % cp],
    }


def strip_ours(hooks):
    """Remove harness entries from every event; drop matcher groups left empty."""
    removed = 0
    for event in list(hooks):
        groups = hooks[event]
        if not isinstance(groups, list):
            continue
        keep = []
        for g in groups:
            if not isinstance(g, dict) or not isinstance(g.get("hooks"), list):
                keep.append(g)
                continue
            before = len(g["hooks"])
            g["hooks"] = [h for h in g["hooks"] if not (isinstance(h, dict) and is_ours(h.get("command")))]
            removed += before - len(g["hooks"])
            if g["hooks"]:
                keep.append(g)
        if keep:
            hooks[event] = keep
        else:
            del hooks[event]
    return removed


def write_atomic(path, text):
    d = os.path.dirname(path) or "."
    if not os.path.isdir(d):
        os.makedirs(d)
    tmp = path + ".tmp-agentic-workflow"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    if os.path.exists(path):
        os.chmod(tmp, os.stat(path).st_mode & 0o7777)
    os.replace(tmp, path)


def backup_once(path):
    bak = path + ".pre-agentic-workflow"
    if os.path.exists(path) and not os.path.exists(bak):
        with open(path, "rb") as src, open(bak, "wb") as dst:
            dst.write(src.read())
        return bak
    return None


def claude(a):
    path = os.path.realpath(os.path.expanduser(a.settings))  # a symlinked settings.json is edited in place
    data = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            data = json.loads(raw) if raw.strip() else {}
        except (OSError, ValueError) as e:
            print("REFUSED: %s is not valid JSON (%s); left untouched. Fix it, then re-run." % (path, e))
            return 3
        if not isinstance(data, dict) or not isinstance(data.get("hooks", {}), dict):
            print("REFUSED: %s has an unexpected shape (top level or .hooks is not an object); left untouched." % path)
            return 3
        odd = sorted(k for k, v in data.get("hooks", {}).items() if not isinstance(v, list))
        if odd:
            print("REFUSED: %s: hooks.%s is not a list of matcher groups; left untouched. Fix it, then re-run."
                  % (path, ", hooks.".join(odd)))
            return 3
    before = json.dumps(data, indent=2, sort_keys=False, ensure_ascii=False)
    hooks = data.setdefault("hooks", {})
    removed = strip_ours(hooks)
    if not a.remove:
        for event, cmds in wanted(os.path.expanduser(a.hooks)).items():
            hooks.setdefault(event, []).append({"hooks": [{"type": "command", "command": c} for c in cmds]})
    if not hooks:
        del data["hooks"]
    after = json.dumps(data, indent=2, sort_keys=False, ensure_ascii=False)
    if after == before:
        print("ok   %s already %s" % (path, "has no harness hooks" if a.remove else "wired"))
        return 0
    added = 0 if a.remove else sum(len(v) for v in wanted(a.hooks).values())
    if a.dry_run:
        print("would: edit %s (remove %d harness hook entr%s, add %d)" % (path, removed, "y" if removed == 1 else "ies", added))
        return 0
    bak = backup_once(path)
    write_atomic(path, after + "\n")
    print("%s %s: removed %d old harness entr%s, added %d%s" % (
        "unwired" if a.remove else "wired", path, removed, "y" if removed == 1 else "ies", added,
        (" (backup: %s)" % bak) if bak else ""))
    return 0


def pi(a):
    ext_dir = os.path.expanduser(a.ext_dir)
    shim = os.path.join(ext_dir, "harness-context.ts")
    root = os.path.realpath(os.path.expanduser(a.root))
    text = ("// Installed by agentic-workflow install.sh: loads the harness's Pi extension (context pack +\n"
            "// workflow router) from the clone, so `git pull` updates it. Remove with install.sh --uninstall.\n"
            "export { default } from %s;\n" % json.dumps(os.path.join(root, "pi", "harness-context.ts")))
    cur = None
    if os.path.lexists(shim):
        try:
            with open(shim) as f:
                cur = f.read()
        except OSError:
            cur = ""
    if a.remove:
        if cur is None:
            print("ok   no Pi shim at %s" % shim)
        elif SHIM_MARK in cur:
            if a.dry_run:
                print("would: rm %s" % shim)
            else:
                os.remove(shim)
                print("removed %s" % shim)
        else:
            print("left %s alone: it is not the harness shim" % shim)
        return 0
    if cur == text:
        print("ok   %s" % shim)
        return 0
    if cur is not None and SHIM_MARK not in cur:
        print("REFUSED: %s exists and is not the harness shim; move it, then re-run." % shim)
        return 3
    if a.dry_run:
        print("would: write %s -> %s/pi/harness-context.ts" % (shim, root))
        return 0
    write_atomic(shim, text)
    print("wrote %s (Pi loads it at the next session start)" % shim)
    return 0


def main(argv):
    ap = argparse.ArgumentParser(prog="wire.py")
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("claude")
    c.add_argument("--settings", required=True)
    c.add_argument("--hooks", required=True)
    p = sub.add_parser("pi")
    p.add_argument("--ext-dir", dest="ext_dir", required=True)
    p.add_argument("--root", required=True)
    for s in (c, p):
        s.add_argument("--dry-run", action="store_true")
        s.add_argument("--remove", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "claude":
        return claude(a)
    if a.cmd == "pi":
        return pi(a)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
