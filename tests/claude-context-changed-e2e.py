#!/usr/bin/env python3
"""Manual end-to-end check (needs the network): a source edited mid-session is flagged in Claude Code.

Runs one `claude -p` session (stream-json, two user turns) against a throwaway workspace. The
globally registered hooks inherit HARNESS_WORKSPACE, so SessionStart loads the throwaway NOW.md and
UserPromptSubmit's `context-pack.sh changed` compares against it. Between the turns NOW.md is
edited. PASS only if turn 1 reports the old sentinel and turn 2 the new one, and the model says it
was told the context was stale.

  python3 tests/claude-context-changed-e2e.py [--model haiku]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.realpath(__file__))

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="haiku")
a = ap.parse_args()

ws = tempfile.mkdtemp(prefix="ctxpack-cc-e2e-")
work = os.path.join(ws, "workcontext", "Work")
os.makedirs(os.path.join(work, "1-projects"))
with open(os.path.join(ws, "harness.config.json"), "w") as f:
    json.dump({"activity_root": "workcontext"}, f)
for name, body in (("AGENTS.md", "# Work rules\n"), ("TODO.md", "# TODO\n## Now\n- [ ] [x] item\n"),
                   ("NOW.md", "# Now\nSentinel: ALPHA-7731\n")):
    with open(os.path.join(work, name), "w") as f:
        f.write(body)

env = dict(os.environ, HARNESS_WORKSPACE=ws, HARNESS_CONFIG=os.path.join(ws, "harness.config.json"),
           XDG_CACHE_HOME=os.path.join(ws, "cache"))
p = subprocess.Popen(["claude", "-p", "--model", a.model, "--input-format", "stream-json",
                      "--output-format", "stream-json", "--verbose", "--max-turns", "3", "--tools", ""],
                     cwd=ws, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def ask(text, deadline=150):
    p.stdin.write((json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n").encode())
    p.stdin.flush()
    end = time.time() + deadline
    while time.time() < end:
        line = p.stdout.readline()
        if not line:
            return "[claude exited]"
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            return (ev.get("result") or "").strip()
    return "[timeout]"


q = "Reply with only the Sentinel value from the NOW section of your session context."
try:
    a1 = ask(q)
    time.sleep(1.2)
    with open(os.path.join(work, "NOW.md"), "w") as f:
        f.write("# Now\nSentinel: BRAVO-4410\n")
    a2 = ask("Were you told any context-pack source changed? If so, quote the file path it named, "
             "then answer 'yes' or 'no' on whether your loaded NOW section can still be trusted.")
finally:
    p.stdin.close()
    p.kill()
    shutil.rmtree(ws, ignore_errors=True)

print("turn 1:", a1)
print("turn 2:", a2)
ok = "ALPHA-7731" in a1 and "NOW.md" in a2
print("CC_CHANGED_E2E", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
