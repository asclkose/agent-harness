#!/usr/bin/env python3
"""Manual end-to-end check (needs the network): a source edited mid-session reaches a live Pi session.

Runs Pi over RPC against a throwaway workspace (HARNESS_WORKSPACE), asks for NOW.md's sentinel,
edits NOW.md, asks again. PASS only if the model saw the old sentinel first and the new one second,
which proves harness-context.ts noticed the edit, rebuilt the pack, and Pi sent the new section.

  python3 tests/pi-context-refresh-e2e.py [--model claude-haiku-4-5]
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
R = os.path.dirname(HERE)

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="claude-haiku-4-5")
ap.add_argument("--provider", default="litellm")
a = ap.parse_args()

ws = tempfile.mkdtemp(prefix="ctxpack-e2e-")
work = os.path.join(ws, "workcontext", "Work")
os.makedirs(os.path.join(work, "1-projects"))
with open(os.path.join(ws, "harness.config.json"), "w") as f:
    json.dump({"activity_root": "workcontext"}, f)
for name, body in (("AGENTS.md", "# Work rules\n"), ("TODO.md", "# TODO\n## Now\n- [ ] [x] item\n"),
                   ("NOW.md", "# Now\nSentinel: ALPHA-7731\n")):
    with open(os.path.join(work, name), "w") as f:
        f.write(body)

env = dict(os.environ, HARNESS_WORKSPACE=ws, HARNESS_CONFIG=os.path.join(ws, "harness.config.json"),
           XDG_CACHE_HOME=os.path.join(ws, "cache"), HARNESS_ROOT=R)
p = subprocess.Popen(["pi", "--mode", "rpc", "--provider", a.provider, "--model", a.model, "--no-session",
                      "--no-mcp", "--no-tools", "--no-skills", "--no-prompt-templates"],
                     cwd=ws, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def ask(i, text, deadline=150):
    p.stdin.write((json.dumps({"id": "q%d" % i, "type": "prompt", "message": text}) + "\n").encode())
    p.stdin.flush()
    answer, notes, end = "", [], time.time() + deadline
    while time.time() < end:
        line = p.stdout.readline()
        if not line:
            break
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "extension_ui_request" and ev.get("method") == "notify":
            notes.append(ev.get("message"))
        if ev.get("type") == "message_end" and (ev.get("message") or {}).get("role") == "assistant":
            answer = "".join(c.get("text", "") for c in ev["message"].get("content", []) if isinstance(c, dict))
        if ev.get("type") == "agent_settled":
            break
    return answer.strip(), notes


q = "No tools. Reply with only the Sentinel value from the NOW section of your context."
try:
    a1, n1 = ask(1, q)
    time.sleep(1.2)
    with open(os.path.join(work, "NOW.md"), "w") as f:
        f.write("# Now\nSentinel: BRAVO-4410\n")
    a2, n2 = ask(2, q + " (It may have changed.)")
finally:
    p.kill()
    shutil.rmtree(ws, ignore_errors=True)

print("turn 1:", a1, "| notices:", n1)
print("turn 2:", a2, "| notices:", n2)
ok = "ALPHA-7731" in a1 and "BRAVO-4410" in a2
print("PI_REFRESH_E2E", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
