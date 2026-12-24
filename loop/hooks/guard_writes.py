#!/usr/bin/env python3
"""
PreToolUse guard (Bash, Monitor, Write/Edit of run state, outward MCP tools) — the irreversibility rail.

Scope: this is a seatbelt for an HONEST agent making a mistake, not a jail for a hostile one. It
understands quoting, continuations, flags and compound lines, but shell indirection (`g=git; $g
push`, `$(which harness)`, runpy) can always defeat a pattern matcher. The real fences are
read-only prod credentials and human-only merge/deploy approval.

Enforces the invariants deterministically, regardless of what the model "decides":
  * prod is read-only; writes land in the sandbox/staging environment first;
  * no destructive commands;
  * no ship action (PR create/merge, push, publish, release) until ALL gates are
    PASS *and* a human has run `harness approve`.

Blocks by exiting 2 with a stderr reason (Claude Code surfaces it as a denial).
Fail-open on parse errors so a hook bug can't brick the session — but the
denylist patterns are matched defensively. A human can override the prod block
for one command with HARNESS_ALLOW_PROD=1 (documented escape hatch).

STACK-AGNOSTIC: the lists below cover common cloud/infra CLIs by *verb*. Point it
at YOUR environment with a profile (see load_profile / profiles/*.json) rather than
editing this file: `extra_prod` adds prod signals, `sandbox_allow` lets your staging
target through, `hard_prod` vetoes the allowlist. See docs/PORTING.md.
"""
from __future__ import annotations
import json
import os
import re
import shlex
import sys
from pathlib import Path

def home() -> Path:
    return Path(os.environ.get("HARNESS_HOME") or Path(__file__).resolve().parent.parent)

def runs_dir() -> Path:
    return Path(os.environ["HARNESS_RUNS"]).expanduser() if os.environ.get("HARNESS_RUNS") else home() / "runs"

def load_profile() -> dict:
    """Optional project profile (repoints prod identifiers + a sandbox allowlist) from
    $HARNESS_PROFILE, else $HARNESS_HOME/profile.json. Absent -> {} (generic defaults).
      extra_prod:    [regex]  additional patterns that mark a command as prod (blocked)
      hard_prod:     [regex]  signals that VETO the sandbox allowlist (never treat as sandbox)
      sandbox_allow: [regex]  a write matching one of these (and no hard_prod) is allowed
      mcp_veto:      [regex]  MCP tool name + JSON input; blocked even after human approval
    """
    p = os.environ.get("HARNESS_PROFILE")
    path = Path(p) if p else (home() / "profile.json")
    try:
        if path.exists():
            prof = json.loads(path.read_text())
            return prof if isinstance(prof, dict) else {}
    except Exception:
        pass
    return {}

# `git` may carry global options before the subcommand: `git -C <dir> push`, `git -c k=v push`.
GIT = r"\bgit(?:\s+(?:-C\s+\S+|-c\s+\S+|--(?:git-dir|work-tree|namespace)\s+\S+|--[\w-]+(?:=\S+)?|-[a-zA-Z]))*\s+"
# kubectl/helm may carry flags (and their values) before the verb: `kubectl --context X -n Y delete`.
KFLAGS = r"(?:\s+--?\w[\w-]*(?:[=\s]+(?!-)\S+)?)*"   # `--x` parses one way only: no backtracking blowup

# gh groups accept a persistent -R/--repo before the verb: `gh pr -R o/r merge 1`.
GH = r"\bgh(?:\s+(?:-R|--repo)(?:=|\s+)\S+)?\s+"   # gh -R o/r pr create
GHR = r"(?:\s+(?:-R|--repo)(?:=|\s+)\S+)?"

DESTRUCTIVE = [
    r"\brm\s+-[rf]{1,2}\s+(/|~|\*|\$HOME|\.)(\s|$)",
    r":\(\)\s*\{\s*:\s*\|\s*:&\s*\}\s*;\s*:",   # fork bomb
    r"\bmkfs\b", r"\bdd\s+if=", r">\s*/dev/sd[a-z]", r"\bchmod\s+-R\s+777\s+/",
    # force: --force, any short-flag cluster containing f (-f, -fu), or a +refspec
    GIT + r"push\b[^\n;|&]*(?:--force\b|\s-[a-zA-Z]*f[a-zA-Z]*\b|\s\+\S+)",
]
PROD = [
    # --- name / identity signals (defense-in-depth; add your own via profile extra_prod) ---
    # deploy-shaped only. NOTE: bare target-name flags (--context/--env/KUBECONFIG) are
    # deliberately NOT here — they appear on READ commands too (`kubectl get --context prod`),
    # and blocking reads breaks the DQ oracle's ability to inspect prod. Blocking is
    # verb-driven (below); put bare names in a profile's `hard_prod` instead.
    r"--stage[=\s]+\S*([Pp]rod|[Gg]amma)",
    r"aws\s+[^\n]*--profile\s+\S*prod",
    r"AWS_(DEFAULT_)?PROFILE[=\s]+\S*prod",     # env-var prod-profile bypass
    r"\bterminate-instances\b", r"\bdelete-(stack|bucket|table|db-instance|object)\b",
    # --- other clouds / infra tooling: mutating subcommands ---
    # gcloud: flags (with = or a value) may sit anywhere before the verb
    # (reads and local config are exempt: logging read, list, describe, config set)
    # gcloud and bq writes: gcloud_writes() / bq_writes() below read the command word itself
    r"\bgcloud\b[^\n]*\ssubscriptions\s+pull\b[^\n]*--auto-ack",
    r"\bgcloud\b[^\n]*\s(?:compute\s+ssh|scheduler\s+jobs\s+run|run\s+jobs\s+execute)\b",
    r"\bgsutil" + KFLAGS + r"\s+(mv|rm|rb|mb|setmeta|rewrite|compose|(?:iam|acl|defacl)\s+(?:ch|set)|"
    r"(?:lifecycle|cors|versioning|web|logging|label|notification|kms|ubla|pap|rpo|autoclass|defstorageclass|"
    r"requesterpays|bucketpolicyonly|retention)\s+(?:set|ch|create|delete|on|off|enable|disable|watchbucket|"
    r"stopchannel|lock|temp|event|clear))\b",   # cp/rsync: by direction, see copy_writes()
    r"\baz\s+[a-z0-9-]+\s+(create|delete|update|set|deploy|start|stop|restart|purge)\b",
    r"\bkubectl" + KFLAGS + r"\s+(apply|delete|create|replace|patch|scale|drain|cordon|uncordon|rollout(?!\s+(?:status|history)\b)|exec|edit|set|label|annotate|run|taint|expose|autoscale|debug)\b",
    r"\bkubectl" + KFLAGS + r"\s+argo\s+rollouts" + KFLAGS + r"\s+(undo|promote|restart|abort|retry|set|pause|resume|create|delete|terminate)\b",
    r"\bkubectl-argo-rollouts" + KFLAGS + r"\s+(undo|promote|restart|abort|retry|set|pause|resume|create|delete|terminate)\b",
    r"\bhelm" + KFLAGS + r"\s+(install|upgrade|uninstall|rollback|delete)\b",
    r"\b(?:terraform|tofu)(?:\s+-\S+)*\s+(apply|destroy|import|taint|untaint|refresh|force-unlock|workspace\s+delete|state\s+(rm|mv|push|replace-provider))\b",
    r"\bpulumi\s+(up|destroy|refresh)\b",
    r"\b(flyway|alembic|liquibase)\b[^\n]*\b(migrate|upgrade|downgrade|update)\b",
    r"(?i)\bpsql\b[^\n]*-c[^\n]*\b(insert|update|delete|drop|truncate|alter)\b",
    r"(?i)\bmysql\b[^\n]*-e[^\n]*\b(insert|update|delete|drop|truncate|alter)\b",
    # --- verb-based data-plane / mutation coverage. A prod target need not carry "prod" in
    #     its name, so we block common cloud mutation verbs (not an exhaustive allow/deny of
    #     every service); sandbox writes clear via a profile allowlist or HARNESS_ALLOW_PROD=1.
    #     Verbs/services not matched here are residual risk — see context/safety-invariants.md. ---
    r"\baws\s+s3\s+(cp|mv|rm|sync)\b",          # high-level S3 writes incl. --recursive / --delete
    # generic AWS mutation verbs; read verbs (get/describe/list/scan/query/head) are
    # deliberately NOT listed. Keying on the verb prefix also fixes the delete-objects
    # (plural) boundary bug and covers ssm send-command / sns publish / sqs send-message /
    # batch submit-job / emr add-steps / lambda|sagemaker invoke.
    r"\baws\s+[a-z0-9-]+\s+(put|delete|update|create|modify|write|upload|copy|restore|purge|batch-write|replace|import|attach|detach|remove|send|publish|submit|add|invoke|authorize|revoke|register|deregister|associate|disassociate|enable|disable|reboot|stop|reset|cancel)-?[a-z-]*\b",
    r"\baws\s+(cloudformation\s+deploy|lambda\s+invoke|stepfunctions\s+start-execution)\b",
    # compute / ETL lifecycle triggers — aws-anchored so a local `run-task.sh` doesn't trip;
    # omits bare 'start' so athena start-query-execution stays readable.
    r"\baws\s+[a-z0-9-]+\s+(start-job-run|start-workflow-run|start-pipeline-execution|start-instances|stop-instances|reboot-instances|run-instances|run-task|run-job-flow)\b",
]
# Ship actions — gated on all-gates-PASS + human approval (not on prod detection).
SHIP = [
    GIT + r"push\b",
    GIT + r"(?:subtree\s+push|send-pack)\b",
    r"\bgit\b[^\n]*\s-c\s*alias\.\S+=\S*push",       # an inline alias for push
    # anything that speaks on GitHub as the user: PRs, reviews, comments, labels, issues
    GH + r"pr" + GHR + r"\s+(new|create|merge|ready|comment|review|edit|close|reopen|update-branch|lock|unlock|revert)\b",
    GH + r"issue" + GHR + r"\s+(new|create|comment|edit|close|reopen|delete|transfer|pin|unpin|lock|unlock|develop)\b",
    GH + r"(?:release" + GHR + r"\s+(new|create|upload|edit|delete)|workflow" + GHR + r"\s+(run|enable|disable)|"
    r"run" + GHR + r"\s+(rerun|cancel|delete)|label" + GHR + r"\s+(create|edit|delete|clone)|"
    r"secret\s+(set|delete)|variable\s+(set|delete)|"
    r"repo\s+(new|create|edit|delete|archive|rename|fork|sync)|gist\s+(new|create|edit|delete)|cache\s+delete)\b",
    # gh api writes are decided by gh_api_writes() below (method and field flags, GET exempt)
    r"\bglab\s+mr\s+(create|merge)\b",
    r"\bnpm\s+publish\b", r"\byarn\s+publish\b", r"\bpnpm\s+publish\b",
    r"\b(twine\s+upload|cargo\s+publish|gem\s+push|mvn\s+deploy)\b",
    r"\bdocker\s+(?:image\s+|manifest\s+)?push\b", r"\bdocker\s+buildx\s+imagetools\s+create\b",
    r"\bdocker\s+(?:buildx\s+)?(?:build|bake)\b[^\n]*(?:\s--push\b|--output[=\s]+\S*type=registry)",
    r"(?<![\w-])g?crane\s+(copy|cp|tag|delete|mutate|append|push|rebase|flatten)\b",
    # code-review CLIs (keep whichever your org uses; harmless if unused)
    r"\bcr\b[^\n]*(--create|--new|--publish|--submit|(^|\s)-n(\s|$))",
]

# AWS CLI global options that take a value (so we skip both flag and value when
# normalizing). No-value flags (--debug, --no-verify-ssl, --no-paginate, …) are handled by
# just dropping the flag. Normalization only WIDENS matching (an interposed global flag like
# `aws --region X s3 cp …` becomes `aws s3 cp …`); it can never fabricate a write verb, so it
# cannot create a false positive on a read.
GLOBAL_VALUE_FLAGS = {
    "--region", "--profile", "--output", "--endpoint-url", "--query", "--color",
    "--ca-bundle", "--cli-read-timeout", "--cli-connect-timeout", "--page-size",
    "--cli-binary-format", "--cli-input-json", "--max-items", "--starting-token",
}

def strip_aws_global_opts(cmd: str) -> str:
    toks = cmd.split()
    out, i, n = [], 0, len(toks)
    while i < n:
        t = toks[i]
        out.append(t)
        i += 1
        if t == "aws":
            while i < n and toks[i].startswith("-"):
                flag = toks[i]
                i += 1
                if "=" not in flag and flag in GLOBAL_VALUE_FLAGS and i < n:
                    i += 1  # drop this flag's value token
    return " ".join(out)

def load_state():
    H = home()
    ap = runs_dir() / "ACTIVE"
    if not ap.exists():
        return None, H
    rid = ap.read_text().strip()
    sp = runs_dir() / rid / "state.json"
    if not rid or not sp.exists():
        return None, H
    try:
        return json.loads(sp.read_text()), H
    except Exception:
        return None, H

def approved(st, H) -> bool:
    """All gates PASS and a human approval that nothing has revoked since: a rejection, a
    move back from ship, a new gate verdict or a new init all void it. The phase field alone is
    never approval (it is just a file)."""
    if not st:
        return False
    gates = st.get("gates", {})
    if not all(gates.get(g) == "PASS" for g in ("review", "dq", "science")):
        return False
    lp = runs_dir() / st["run_id"] / "status.jsonl"
    ok = False
    if lp.exists():
        for line in lp.read_text().splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            ev = e.get("event")
            if ev == "human_approval":
                ok = True
            elif ev in ("human_reject", "gate", "init", "rebuild"):
                ok = False
            elif ev == "advance" and e.get("to") != "ship":
                ok = False
    return ok and st.get("phase") in ("ship", "await_human")


# Only a human approves. An agent running it would turn the human gate into a formality.
# The CLI itself in command position (behind env/sudo/xargs/`sh -c` wrappers), not any path
# that merely contains "harness" (every vault tool lives under agent-harness/).
HARNESS_CMD = (r"^\s*(?:[A-Za-z_]\w*=\S*\s+|(?:timeout(?:\s+-\S+)*\s+\S+|time|env(?:\s+-\S+)*|nohup|nice(?:\s+-n)?(?:\s+-?\d+)?"
               r"|command|exec|eval|sudo(?:\s+-\S+)*|xargs(?:\s+-\S+)*|(?:ba|z|da)?sh(?:\s+-\S+)*\s+-\w*c)\s+)*"
               r"(?:python3?(?:\s+-\S+)*\s+)?(?:\S*/)?harness(?:\.py)?(?:\s+--?[^\s-]\S*(?:\s+(?!-)\S+)?)*?\s+")
APPROVE = HARNESS_CMD + r"approve\b"
# Commands that change which run is guarded; refused while a run is in flight.
RETARGET = HARNESS_CMD + r"(init|set-active|rebuild(?![^\n;|&]*--dry-run))\b"
# MCP tools: an ALLOWLIST of read verbs. Anything else (send, share, publish, click, RSVP,
# rename...) counts as outward-facing during a run; a new tool is blocked until it is known.
MCP_READ = re.compile(r"(?:^|[_-])(get|list|search|read|query|fetch|view|describe|find|lookup|"
                      r"infer|recall|explain|display|download|show|summarize|check)(?:[_-]|$)", re.I)
# A segment led by one of these only reads or prints; its arguments are text, not commands.
READONLY_HEAD = re.compile(r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?:grep|rg|ag|echo|printf|cat|less|more|"
                           r"head|tail|wc|jq|yq|man|which|type|ls|stat|file|"
                           r"git\s+(?:log|grep|show|diff|blame|status|commit))\b")
# Free-text arguments (commit messages, PR bodies, titles, log greps) are not commands.
MESSAGE_ARG = re.compile(r"(\s(?:-a?m|--message|-b|--body|-t|--title|--grep|--notes?|--subject)(?:=|\s+))"
                         r"(\"(?:[^\"\\]|\\.)*\"|'[^']*'|\S+)")


HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")


def _heredoc_delims(line: str):
    """Heredoc delimiters started on this line by a `<<` OUTSIDE quotes (`"use <<EOF"` and
    `1 << shift` in a quoted string are text, not heredocs). Inside `"$(...)"` the shell is
    unquoted again, so `-m "$(cat <<'EOF'` does start one."""
    out, stack, i = [], [], 0          # stack of open contexts: ' " or ( for $(
    while i < len(line):
        c, top = line[i], (stack[-1] if stack else None)
        if top in ("'", '"'):
            if c == "\\" and top == '"':
                i += 2
                continue
            if top == '"' and line.startswith("$(", i):
                stack.append("("); i += 2
                continue
            if c == top:
                stack.pop()
        elif c in "'\"":
            stack.append(c)
        elif c == ")" and top == "(":
            stack.pop()
        elif line.startswith("$(", i):
            stack.append("("); i += 2
            continue
        elif line.startswith("<<", i) and not line.startswith("<<<", i):
            m = HEREDOC.match(line, i)
            if m:
                out.append(m.group(2))
                i = m.end()
                continue
        i += 1
    return out


def heredoc_feeds(cmd: str):
    """Heredoc bodies that are EXECUTED, as extra commands to check: a script fed to a shell
    (`bash <<EOF`, `ssh h bash -s <<EOF`) and SQL fed to bq/psql/mysql on stdin."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        i += 1
        for d in _heredoc_delims(line):
            j = i
            while j < len(lines) and lines[j].strip() != d:
                j += 1
            body = "\n".join(lines[i:j])
            head = strip_lead(line.split("<<", 1)[0])
            if re.match(r"\s*(?:\S*/)?(?:(?:ba|z|da|k)?sh|python3?)(?:\s+-\S+)*\s*$|\s*ssh\b", head):
                out.append(body)
            elif re.search(r"\bbq\b[^\n]*\squery\b", head):
                out.append(head.rstrip() + " " + shlex.quote(body))
            elif re.search(r"\b(?:psql|mysql)\b", head):
                flag = "-c" if "psql" in head else "-e"
                out.append(head.rstrip() + " %s %s" % (flag, shlex.quote(" ".join(body.split()))))
            if j < len(lines):
                i = j + 1
    return out


def strip_heredocs(cmd: str) -> str:
    """Drop heredoc bodies: they are data (a commit message, a file being written), not
    commands, even when they mention `git push` or `kubectl delete`. A body with no
    terminator line is kept: dropping the rest of the command would hide it from every check."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        for d in _heredoc_delims(line):
            j = i
            while j < len(lines) and lines[j].strip() != d:
                j += 1
            if j < len(lines):
                out.append(lines[j]); i = j + 1
    return "\n".join(out)


def split_segments(cmd: str):
    """Split a command line into simple commands like a shell would: on ; & && || | and
    newlines OUTSIDE quotes, after joining backslash-newline continuations and dropping
    heredoc bodies."""
    cmd = strip_heredocs(re.sub(r"\\\n", " ", cmd))
    out, cur, q, i = [], [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if q:
            cur.append(c)
            if c == q[-1]:
                q = None
            elif c == "\\" and q in ('"', "$'") and i + 1 < len(cmd):
                cur.append(cmd[i + 1]); i += 1
        elif c == "$" and cmd.startswith("$'", i):   # ANSI-C quoting: \' does not close it
            q = "$'"; cur.append("$'"); i += 1
        elif c in "'\"":
            q = c; cur.append(c)
        elif c == "\\" and i + 1 < len(cmd):
            cur.append(cmd[i + 1]); i += 1
        elif c == "#" and (not cur or cur[-1].isspace()):
            # a comment: its apostrophes ("# it's") must not open a quote that hides later lines
            while i + 1 < len(cmd) and cmd[i + 1] != "\n":
                i += 1
        elif c == "&" and ((cur and cur[-1] == ">") or cmd.startswith("&>", i)):
            cur.append(c)   # a redirect (2>&1, &>file), not a separator
        elif c in ";&|\n":
            if "".join(cur).strip():
                out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    if "".join(cur).strip():
        out.append("".join(cur))
    return out or [cmd]


VCS_HEAD = re.compile(r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?:git|gh|hg|jj)\b")


def normalize(seg: str, join: bool = True) -> str:
    """What the shell would run, for matching: free-text args dropped, unquoted `#` comments
    dropped, quotes removed (`git "push"`, `pu""sh`) and spaces inside quotes joined so a
    quoted path stays one token (`-C "/a b"` -> `-C /a_b`)."""
    if VCS_HEAD.match(seg):  # -m/-t/-b mean message/title/body only for these
        seg = MESSAGE_ARG.sub(lambda m: m.group(1) + "MSG", seg)
    out, q, i = [], None, 0
    while i < len(seg):
        c = seg[i]
        if q:
            if c == "\\" and q in ('"', "$'") and i + 1 < len(seg):   # \" and ANSI-C \' stay inside
                nxt = seg[i + 1]
                out.append(" " if (q == "$'" and nxt in "ntr") else nxt); i += 2
                continue
            if c == q[-1]:
                q = None
            else:
                out.append("_" if (join and c.isspace()) else c)
        elif seg.startswith("$'", i):
            q = "$'"; i += 2
            continue
        elif c in "'\"":
            q = c
        elif c == "#" and (i == 0 or seg[i - 1].isspace()):
            break
        else:
            out.append(c)
        i += 1
    return "".join(out)


# Flags that take a separate value in the copy commands (`--project p`, `-c container`).
COPY_VALUE_FLAGS = {
    "gsutil": {"-o", "-h", "-a", "-z", "-j", "-x", "-L", "-u"},
    "gcloud": {"--project", "--account", "--configuration", "--impersonate-service-account",
               "--billing-project", "--verbosity", "--format", "--flags-file", "--exclude",
               "--content-type", "--cache-control", "--storage-class", "--predefined-acl",
               "--encryption-key", "--decryption-keys", "--custom-metadata", "--manifest-path",
               "-x", "-s", "-a", "--if-generation-match", "--if-metageneration-match",
               "--content-encoding", "--content-disposition", "--content-language",
               "--additional-headers", "--canned-acl"},
    "kubectl": {"-c", "-n", "-s", "--container", "--namespace", "--context", "--kubeconfig",
                "--cluster", "--user", "--retries", "--server", "--token", "--as"},
}
REMOTE = re.compile(r"^(?:gs|s3)://|^[^/\s:=]+(?:/[^/\s:=]+)?:\S")  # bucket URL, or pod:path / ns/pod:path


def copy_writes(text: str) -> bool:
    """cp / rsync are writes unless they are plainly downloads: the first path is remote
    (gs://, pod:path) and the last is local. Uploads, cloud-to-cloud and stdin-sourced
    copies (`gsutil cp -I gs://b`) are writes."""
    toks = text.split()
    for i, t in enumerate(toks):
        tool = t.rsplit("/", 1)[-1]
        if tool not in COPY_VALUE_FLAGS:
            continue
        rest = toks[i + 1:]
        verbs = (["cp"], ["rsync"]) if tool != "gcloud" else (["storage", "cp"], ["storage", "rsync"])
        pos, j, at = [], 0, None
        while j < len(rest):
            a = rest[j]
            if a.startswith("-") and a != "-":   # a lone `-` is stdout/stdin, a path
                j += 2 if (a in COPY_VALUE_FLAGS[tool] and "=" not in a) else 1
                continue
            pos.append(a)
            j += 1
        for v in verbs:
            for k in range(len(pos) - len(v) + 1):
                if pos[k:k + len(v)] == v:
                    at = k + len(v)
                    break
            if at is not None:
                break
        if at is None:
            continue
        paths = pos[at:]
        if not any(REMOTE.match(x) for x in paths):
            continue
        if REMOTE.match(paths[0]) and not REMOTE.match(paths[-1]):
            continue  # download
        return True
    return False


# gcloud: the command word decides. Flags may sit anywhere; args after the verb (an instance
# named `read-replica-1`, a `$(gcloud ... list)` substitution, `--format list`) do not count.
GCLOUD_VALUE_FLAGS = {"--project", "--account", "--configuration", "--impersonate-service-account",
                      "--billing-project", "--verbosity", "--format", "--flags-file", "--zone",
                      "--region", "--filter", "--limit", "--sort-by", "--page-size", "--location",
                      "--cluster"}
GCLOUD_WRITE = {"create", "delete", "update", "deploy", "set", "add", "remove", "import", "enable",
                "disable", "stop", "start", "restart", "resize", "patch", "rm", "mv", "reset",
                "cancel", "rollback", "promote", "apply", "publish", "submit", "execute",
                "upgrade", "scp", "undelete", "attach", "detach", "abandon", "recreate", "migrate",
                "suspend", "resume", "replace", "rotate", "destroy", "revoke"}
# read VERBS only: `versions`, `logs`, `access` are group names (`secrets versions add` is a write)
GCLOUD_READ = {"list", "describe", "read", "get", "print", "search", "lookup", "check", "validate",
               "show", "explain", "tail", "wait"}
GCLOUD_READ_EXACT = {"start-iap-tunnel", "sign-jwt", "sign-blob"}


def gcloud_writes(text: str, raw: str = "") -> bool:
    toks = text.split()
    for i, t in enumerate(toks):
        if re.sub(r"^.*?(?:\$\(|`)", "", t).rsplit("/", 1)[-1] != "gcloud":
            continue
        path, j = [], i + 1
        while j < len(toks) and len(path) < 8:
            a = toks[j]
            if a.startswith(("$(", "`")):
                break
            if a.startswith("-"):
                j += 2 if (a in GCLOUD_VALUE_FLAGS) else 1
                continue
            path.append(a.rstrip(")`"))
            j += 1
        if not path or path[0] in ("config", "auth", "components", "help", "info", "topic", "version"):
            continue
        if path[0] == "storage" and len(path) > 1 and path[1] in ("cp", "rsync"):
            continue  # copy_writes() decides by direction
        # Cloud Deploy's group is literally named `deploy`
        for w in path[1 if path[0] == "deploy" and len(path) > 1 else 0:]:
            base = w.split("-")[0]
            if w == "execute-sql":   # spanner: a write only if the SQL is one
                return sql_writes(_flag_value(raw or text, "--sql"))
            if base in GCLOUD_READ or w in GCLOUD_READ_EXACT:
                break
            if base in GCLOUD_WRITE:
                return True
    return False


BQ_VALUE_FLAGS = {"--project_id", "--dataset_id", "--location", "--format", "--api", "--apilog",
                  "--api_version", "--bigqueryrc", "--job_id", "--max_rows_per_request",
                  "--credential_file", "--service_account", "--trace"}
BQ_WRITE = {"rm", "mk", "load", "cp", "update", "insert", "truncate", "cancel", "extract",
            "add-iam-policy-binding", "remove-iam-policy-binding", "set-iam-policy", "undelete"}
# SQL that changes data or schema, matched after string literals and comments are removed
BQ_DML = re.compile(r"(?i)\b(?:delete\s+(?:from\s+)?[`\w]|insert\s+(?:into\s+)?[`\w]|update\s+\S+\s+set\b|"
                    r"merge\s+(?:into\s+)?\S+|drop\s+(?:materialized\s+|external\s+|snapshot\s+)?(?:table|view|schema|"
                    r"dataset|function|procedure|model)|truncate\s+table|alter\s+(?:table|view|schema|materialized)|"
                    r"create\s+(?:or\s+replace\s+)?(?!temp(?:orary)?\s)(?:external\s+|snapshot\s+)?(?:materialized\s+)?"
                    r"(?:table|view|schema|function|procedure|model)|export\s+data\b|load\s+data\b|"
                    r"(?:grant|revoke)\s+\S+(?:\s*,\s*\S+)*\s+on\b)")
SQL_INERT = re.compile(r"--[^\n]*|#[^\n]*|/\*.*?\*/|'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\"", re.S)


def sql_writes(sql: str) -> bool:
    return sql is None or bool(BQ_DML.search(SQL_INERT.sub(" ", sql)))


def _flag_value(raw: str, flag: str):
    """The value of `--flag=v` / `--flag v` in a shell segment; None if unreadable."""
    try:
        argv = shlex.split(raw)
    except ValueError:
        return None
    for i, a in enumerate(argv):
        if a.startswith(flag + "="):
            return a[len(flag) + 1:]
        if a == flag and i + 1 < len(argv):
            return argv[i + 1]
    return ""


def bq_writes(raw: str) -> bool:
    try:
        argv = shlex.split(raw)
    except ValueError:
        # unbalanced quotes: no reliable reading, so any bq query/write verb counts
        return bool(re.search(r"\bbq\b[^\n]*\s(?:query|%s)\b" % "|".join(sorted(BQ_WRITE)), raw))
    for i, t in enumerate(argv):
        if re.sub(r"^.*?(?:\$\(|`)", "", t).rsplit("/", 1)[-1] != "bq":
            continue
        j, cmd = i + 1, None
        while j < len(argv):
            a = argv[j]
            if a.startswith("-") and not re.search(r"\s", a):
                j += 2 if (a in BQ_VALUE_FLAGS) else 1
                continue
            cmd = a
            break
        if cmd in BQ_WRITE:
            return True
        if cmd == "query":
            rest = argv[j + 1:]
            if any(r.split("=")[0] in ("--destination_table", "--replace", "--append_table") for r in rest):
                return True
            # a flag is one dash-led token; a SQL string may itself start with a `--` comment
            sql = " ".join(r for r in rest if not (r.startswith("-") and not re.search(r"\s", r)))
            if BQ_DML.search(SQL_INERT.sub(" ", sql)):
                return True
    return False


# Wrappers and shell keywords in front of the real command: `do mix deploy`, `(harness approve)`,
# `sudo -E`, `env -u X`, `uv run --project d`, `xargs -n1`. Stripped so anchored rules see it.
LEAD_FORMS = [re.compile(x) for x in (
    r"^\s*[({!]\s*",
    r"^\s*[A-Za-z_]\w*=(?:\"[^\"]*\"|'[^']*'|[^\s$`'\"]*)\s+",
    r"^\s*(?:do|then|else|elif|if|while|until|nohup|exec|eval|builtin)\s+",
    r"^\s*time(?:\s+-p)?\s+",
    r"^\s*command(?:\s+-[pvV])?\s+",
    r"^\s*(?:\S*/)?env(?:\s+(?:-u\s*\S+|--unset=\S+|-C\s*\S+|--chdir=\S+|-[i0]|--ignore-environment))*\s+",
    r"^\s*sudo(?:\s+(?:-[ugChDpRrTt]\s*\S+|--[\w-]+=\S+|-[A-Za-z]+|--[\w-]+))*\s+",
    r"^\s*nice(?:\s+-n\s*-?\d+|\s+--adjustment=-?\d+|\s+-?\d+)?\s+",
    r"^\s*timeout(?:\s+-[sk]\s*\S+|\s+--(?:signal|kill-after)[=\s]+\S+|\s+--[\w-]+(?:=\S+)?|\s+-[A-Za-z]+)*\s+\S+\s+",
    r"^\s*setsid(?:\s+-[A-Za-z]+|\s+--[\w-]+)*\s+",
    r"^\s*flock(?:\s+-[nsxuoE]\w*|\s+-w\s*\S+|\s+--[\w-]+(?:=\S+)?)*\s+\S+\s+(?!-c\b)",
    r"^\s*stdbuf(?:\s+-\S+)*\s+",
    r"^\s*xargs(?:\s+(?:-[nPLsdIEa]\s*\S+|--[\w-]+(?:=\S+)?|-[A-Za-z0-9]+))*\s+",
    r"^\s*(?:uv|poetry|pipenv|pdm|hatch)\s+run(?:\s+(?:--(?:project|directory|with|with-requirements|python|"
    r"env-file|package|group|extra|index|index-url)[=\s]+\S+|-p\s*\S+|--?\w[\w-]*))*\s+",
)]


def strip_lead(seg: str) -> str:
    for _ in range(16):
        for r in LEAD_FORMS:
            m = r.match(seg)
            if m and 0 < m.end() < len(seg):
                seg = seg[m.end():]
                break
        else:
            break
    return seg


# Commands that run a script given as a string: `bash -lc '...'`, `tmux new -d '...'`, `ssh h '...'`
SHELL_C = re.compile(r"(?:^|\s)(?:\S*/)?(?:ba|z|da|k)?sh(?:\s+(?:--[\w-]+|[-+][A-Za-z]*o\s+\w+|[-+][A-Za-z]+))*?\s+-[A-Za-z]*c[A-Za-z]*\s+"
                     r"(\$'(?:[^'\\]|\\.)*'|'[^']*'|\"(?:[^\"\\]|\\.)*\")")
SCRIPT_HOSTS = re.compile(r"^\s*(?:tmux|screen|ssh|watch|su|script|nohup|setsid|parallel|flock)\b")
QUOTED = re.compile(r"\$'(?:[^'\\]|\\.)*'|'[^']*'|\"(?:[^\"\\]|\\.)*\"")


def _unquote(q: str) -> str:
    if q.startswith("$'"):
        return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\n"}.get(m.group(1), m.group(1)), q[2:-1])
    if q.startswith('"'):
        return re.sub(r'\\(["\\$`])', r"\1", q[1:-1])
    return q[1:-1]


def _substitutions(seg: str):
    """Bodies of $(...) and `...` command substitutions (they run, wherever they sit)."""
    out, i = [], 0
    while i < len(seg):
        if seg[i] == "'" or seg.startswith("$'", i):   # single quotes: no substitution inside
            j = i + (2 if seg[i] == "$" else 1)
            while j < len(seg) and seg[j] != "'":
                j += 2 if (seg[i] == "$" and seg[j] == "\\") else 1
            i = j + 1
            continue
        if seg.startswith("$(", i) and not seg.startswith("$((", i):
            depth, j = 1, i + 2
            while j < len(seg) and depth:
                depth += {"(": 1, ")": -1}.get(seg[j], 0)
                j += 1
            out.append(seg[i + 2:j - 1])
            i = j
        elif seg[i] == "`":
            j = seg.find("`", i + 1)
            if j < 0:
                break
            out.append(seg[i + 1:j])
            i = j + 1
        else:
            i += 1
    return out


# options that take a value, so the command after them can be found
HOST_VALUE_OPTS = {"tmux": set("stncxyeFTE"), "ssh": set("pilFJLRDbcEeImOQSWw"), "watch": set("nd")}
HOST_CMD = re.compile(r"^\s*(tmux)\s+(?:new-session|new|new-window|neww|split-window|splitw|respawn-pane)\b(.*)$"
                      r"|^\s*(ssh)\b(.*)$|^\s*(watch)\b(.*)$", re.S)


def _host_command(seg: str):
    m = HOST_CMD.match(seg)
    if not m:
        return None
    tool, rest = next((m.group(k), m.group(k + 1)) for k in (1, 3, 5) if m.group(k))
    try:
        argv = shlex.split(rest)
    except ValueError:
        return None
    i, need_host = 0, tool == "ssh"
    while i < len(argv):
        a = argv[i]
        if a.startswith("-") and len(a) > 1:
            i += 2 if (len(a) == 2 and a[1] in HOST_VALUE_OPTS[tool]) else 1
            continue
        if need_host:
            need_host = False
            i += 1
            continue
        return " ".join(argv[i:])
    return None


def inner_scripts(seg: str):
    """Scripts a segment runs: command substitutions, `sh -c '...'`, and the command given to
    tmux/ssh/watch. Text in a commit message or an echo is not a script."""
    out = _substitutions(seg)
    lead = strip_lead(seg)
    if VCS_HEAD.match(lead):
        lead = MESSAGE_ARG.sub(" MSG", lead)
    elif READONLY_HEAD.match(normalize(lead)):
        return [x for x in out if x.strip()]
    out += [_unquote(m.group(1)) for m in SHELL_C.finditer(lead)]
    hc = _host_command(lead)
    if hc:
        out.append(hc)
    if SCRIPT_HOSTS.match(lead):
        out += [_unquote(q) for q in QUOTED.findall(lead)]
    return [x for x in out if x.strip()]


def gh_api_writes(text: str) -> bool:
    if not re.search(r"\bgh\s+api\b", text):
        return False
    m = re.search(r"(?:^|\s)(?:-X|--method)(?:=|\s*)([A-Za-z]+)", text)
    if m:
        return m.group(1).upper() != "GET"
    if re.search(r"\bgh\s+api\s+graphql\b", text):
        # a query read from a file or stdin cannot be checked: treat it as a write
        return bool(re.search(r"\bmutation\b|=@|--input\b", text))
    # gh api turns any field flag into a POST unless a method says otherwise
    return bool(re.search(r"\s(?:-[fF]\S*|--field\b|--raw-field\b|--input\b)", text))


def touches_run_files(seg: str, cwd: str = "") -> bool:
    """A shell write whose TARGET is the run's own state (forging approval, dropping ACTIVE,
    deleting the run). Judged per simple command, quotes removed, and each path resolved
    (relative to `cwd`, `//`, `/./`, `/../`) so `cd <runs> && rm ACTIVE` is seen too. Reads,
    copies OUT of the run, and writes elsewhere (evidence/, /tmp) are fine."""
    def absolute(tok):
        pre = re.match(r"^(\d?>>?\|?|[<>])?(.*)$", tok)
        lead_op, path = pre.group(1) or "", pre.group(2)
        if not path or path.startswith(("$", "-")) or "://" in path:
            return tok
        if "/" not in path and path not in ("ACTIVE", "state.json", "status.jsonl", ".stopmeta.json") \
                and not os.path.isdir(os.path.join(cwd or "/", path)):
            return tok
        full = os.path.normpath(os.path.join(cwd or "/", os.path.expanduser(path)))
        return lead_op + full
    text = " ".join(absolute(t) for t in normalize(seg, join=False).split())
    text = re.sub(r"/{2,}", "/", text)
    rd = re.escape(str(runs_dir()).rstrip("/"))
    base = r"(?:" + rd + r"|\$\{?HARNESS_RUNS\}?)"
    state = r"(?:status\.jsonl|state\.json|ACTIVE|\.stopmeta\.json)\b"
    target = base + r"/(?:[^\s/]+/)?" + state
    run_dir = base + r"(?:/[^\s/]+)?/?(?=\s|$)"          # the runs dir, or one run's dir
    return bool(
        re.search(r">>?\|?\s*" + target, text)
        or re.search(r"\btee\b(?:\s+-\S+)*(?:\s+\S+)*?\s+" + target, text)
        or re.search(r"\b(?:rm|unlink|shred|truncate|touch|sed\s+-i\S*|perl\s+-\S*i\S*)\b[^\n]*\s" + target, text)
        or re.search(r"\b(?:rm|rmdir)\b[^\n]*\s" + run_dir, text)
        or re.search(r"\bmv\b[^\n]*\s(?:" + target + r"|" + run_dir + r")", text)
        or re.search(r"\b(?:cp|ln|install|rsync)\b[^\n]*\s" + target + r"\s*$", text)
        or re.search(r"\bfind\b[^\n]*" + base + r"[^\n]*\s-(?:delete|exec\s+(?:rm|mv|truncate)|execdir)\b", text))


def deny(reason: str):
    sys.stderr.write("[harness guard] BLOCKED: " + reason + "\n")
    sys.exit(2)

def in_scope(payload) -> bool:
    """HARNESS_GUARD_SCOPE=active-run: guard only the session that owns an unfinished run.
    Installed workspace-wide, the guard must not block other sessions' everyday work (an
    end-of-day `git push`) while a gated run exists elsewhere, nor anything when none does.
    It fails CLOSED when the ACTIVE pointer exists but its state cannot be read. Default
    scope ("always") keeps the standalone engine's behavior."""
    if os.environ.get("HARNESS_GUARD_SCOPE") != "active-run":
        return True
    ap = runs_dir() / "ACTIVE"
    if not ap.exists():
        return False
    rid = ap.read_text().strip()
    sp = runs_dir() / rid / "state.json" if rid else None
    if not rid or not sp.exists():
        return False  # a dangling pointer is no run (cleanup must not lock every session)
    st, _h = load_state()
    if st is None:
        return True   # the run exists but its state is unreadable: fail closed
    if st.get("status") in ("done", "failed", "exhausted", "blocked"):
        return False
    owner, sid = st.get("owner_session"), payload.get("session_id")
    if not owner:
        return False  # nobody drives an ownerless run; a session must `harness claim` it first
    return not (sid and owner != sid)


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0
    if not isinstance(payload, dict):
        return 0
    tool = payload.get("tool_name") or ""
    tin = payload.get("tool_input") or {}
    try:
        if not in_scope(payload):
            return 0
    except Exception as e:
        sys.stderr.write(f"[harness guard] non-fatal, allowing: {e}\n")
        return 0
    try:
        if tool.startswith("mcp__"):
            name = tool.split("__")[-1]
            # the profile's vetoes hold even after approval (a merge, a deploy label)
            for pat in (load_profile().get("mcp_veto") or []):
                try:
                    hitm = re.search(pat, tool + " " + json.dumps(tin, sort_keys=True))
                except re.error as e:
                    deny(f"profile mcp_veto has an invalid regex /{pat}/ ({e}); fix the profile.")
                if hitm and os.environ.get("HARNESS_ALLOW_PROD") != "1":
                    deny(f"MCP tool {tool} matches the profile's veto /{pat}/; a human does this one.")
            if not MCP_READ.search(name):
                st, H = load_state()
                if not approved(st, H):
                    deny(f"tool {tool} is not a known read during a gated run, and the human gate has "
                         "not passed. Ask the human, or finish the run first.")
            return 0
        if tool in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
            fp = str(tin.get("file_path") or tin.get("notebook_path") or "")
            try:
                inside = Path(fp).resolve().is_relative_to(runs_dir().resolve()) if fp else False
            except AttributeError:  # Python < 3.9
                inside = str(Path(fp).resolve()).startswith(str(runs_dir().resolve()) + os.sep)
            rel = Path(fp).resolve().relative_to(runs_dir().resolve()).parts if inside else ()
            if inside and len(rel) <= 2 and rel[-1] in ("status.jsonl", "state.json", "ACTIVE", ".stopmeta.json"):
                deny("run state is written only by the harness CLI (approval and gate verdicts live there).")
            return 0
        if tool not in ("Bash", "Monitor"):
            return 0
        cmd = tin.get("command") or ""
        if not cmd:
            return 0
        allow_prod = os.environ.get("HARNESS_ALLOW_PROD") == "1"
        prof = load_profile()
        lists = {k: list(prof.get(k, [])) for k in ("extra_prod", "sandbox_allow", "hard_prod")}
        for k, pats in lists.items():
            for pat in pats:
                try:
                    re.compile(pat)
                except re.error as e:
                    deny(f"profile {k} has an invalid regex /{pat}/ ({e}); fix the profile. "
                         "Refusing rather than guarding with a hole in it.")
        prod_pats = PROD + lists["extra_prod"]

        def hay(raw):
            # Two readings of the segment: quoted spaces joined (a quoted path stays one
            # token) and kept (SQL inside quotes), plus an aws-global-option-normalized form
            # of each, so an interposed global flag (`aws --region X s3 cp …`) can't hide a verb.
            h = []
            for text in (normalize(raw), normalize(raw, join=False)):
                for t in (text, strip_aws_global_opts(text)):
                    if t not in h:
                        h.append(t)
            return h

        def hit(pat, text):
            return any(re.search(pat, h) for h in hay(text))

        # simple commands as written, plus the scripts they run (`bash -c '...'`, tmux, ssh)
        segs, work = [], [(x, 0) for x in split_segments(cmd)]
        work += [(y, 1) for feed in heredoc_feeds(cmd) for y in split_segments(feed)]
        while work:
            x, d = work.pop(0)
            segs.append(x)
            if d < 3:
                work += [(y, d + 1) for inner in inner_scripts(x) for y in split_segments(inner)]
        cwd = str(payload.get("cwd") or os.getcwd())
        for full_seg in segs:
            lead = strip_lead(full_seg)
            mcd = re.match(r"^\s*(?:cd|pushd)\s+(\S+)\s*$", normalize(lead, join=False))
            if mcd:   # later segments' relative paths resolve from here
                cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(mcd.group(1))))
            if touches_run_files(full_seg, cwd) or touches_run_files(lead, cwd):
                deny("run state is written only by the harness CLI (approval and gate verdicts live there).")
            # text-printing commands are inert unless they run something inside
            bare = MESSAGE_ARG.sub(" MSG", lead) if VCS_HEAD.match(lead) else lead
            if READONLY_HEAD.match(normalize(lead)) and not re.search(r"\$\(|`", bare):
                continue
            # each rule sees the command as written and without its wrappers (`do`, `(`, sudo, env)
            for raw_seg in dict.fromkeys((full_seg, lead)):
                seg = normalize(raw_seg)
                spaced = normalize(raw_seg, join=False)
                if re.search(APPROVE, seg) or re.search(APPROVE, spaced):
                    deny("`harness approve` is for the human only. Ask them to run it themselves "
                         "(in Claude Code: `! harness approve`).")
                if re.search(RETARGET, seg) or re.search(RETARGET, spaced):
                    deny("a gated run is in flight; `harness finish` it before init/set-active/rebuild.")
                for pat in DESTRUCTIVE:
                    if hit(pat, raw_seg):
                        deny(f"destructive pattern /{pat}/ — refused (no override).")
                if not allow_prod:
                    # sandbox_ok only if THIS segment matches the allowlist and no hard-prod signal
                    sandbox_ok = bool(lists["sandbox_allow"]) and any(hit(p, raw_seg) for p in lists["sandbox_allow"]) \
                        and not any(hit(p, raw_seg) for p in lists["hard_prod"])
                    if not sandbox_ok and (copy_writes(spaced) or gcloud_writes(spaced, raw_seg) or bq_writes(raw_seg)):
                        deny("a cloud write (an upload or copy toward cloud storage or a pod, a gcloud or bq "
                             "write) — prod is read-only; downloads and reads are allowed. A human may set "
                             "HARNESS_ALLOW_PROD=1 for one command.")
                    for pat in prod_pats:
                        if hit(pat, raw_seg) and not sandbox_ok:
                            deny(f"prod / irreversible-cloud pattern /{pat}/. prod is read-only; use the "
                                 f"sandbox/staging environment. A human may set HARNESS_ALLOW_PROD=1 for one command.")
                if any(hit(p, raw_seg) for p in SHIP) or gh_api_writes(seg) or gh_api_writes(spaced):
                    st, H = load_state()
                    if not approved(st, H):
                        deny("ship action (push/PR/comment/publish) before the human gate. Required first: all "
                             "gates PASS (`harness gates`) AND the human runs `harness approve` themselves.")
    except SystemExit:
        raise
    except Exception as e:
        sys.stderr.write(f"[harness guard] non-fatal, allowing: {e}\n")
        return 0
    return 0

if __name__ == "__main__":
    sys.exit(main())
