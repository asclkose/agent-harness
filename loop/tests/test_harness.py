#!/usr/bin/env python3
"""
In-depth test suite for the Agentic Dev Harness.

Runs the REAL bin/harness + hooks + lib against an ISOLATED HARNESS_HOME (a temp
dir that symlinks bin/hooks/lib and owns its own runs/), so nothing touches your
real runs/. Prints a typed PASS/FAIL scoreboard and exits non-zero on any failure.

Usage:  python3 tests/test_harness.py
"""
from __future__ import annotations
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
PY = sys.executable

RESULTS = []  # (name, passed, detail)

def check(name, passed, detail=""):
    RESULTS.append((name, bool(passed), detail))
    mark = "PASS" if passed else "FAIL"
    line = f"  [{mark}] {name}"
    if detail and not passed:
        line += f"  -- {detail}"
    print(line)

# --------------------------------------------------------------------------- sandbox
def make_sandbox():
    d = Path(tempfile.mkdtemp(prefix="harness-test-"))
    for sub in ("bin", "hooks", "lib"):
        os.symlink(REAL / sub, d / sub)
    (d / "runs").mkdir()
    return d

def env_for(home, **extra):
    e = dict(os.environ)
    e["HARNESS_HOME"] = str(home)
    # A workspace may export where real runs live and which profile guards them. Inherit
    # either and these tests write runs into the real workspace and guard with its profile.
    for k in ("HARNESS_ALLOW_PROD", "HARNESS_RUNS", "HARNESS_PROFILE", "HARNESS_GUARD_SCOPE"):
        e.pop(k, None)
    e.update(extra)
    return e

def H(home, *args, **extra):
    """Run the harness CLI; return (rc, stdout, stderr)."""
    p = subprocess.run([PY, str(home / "bin" / "harness"), *args],
                       capture_output=True, text=True, env=env_for(home, **extra))
    return p.returncode, p.stdout, p.stderr

def state(home, rid):
    rc, out, _ = H(home, "state", "--id", rid, "--json")
    return json.loads(out)

def hook(home, script, payload, **extra):
    """Run a hook with a JSON payload on stdin; return (rc, stdout, stderr)."""
    p = subprocess.run([PY, str(home / "hooks" / script)],
                       input=json.dumps(payload), capture_output=True, text=True,
                       env=env_for(home, **extra))
    return p.returncode, p.stdout, p.stderr

def drive_to_review(home, rid):
    for ph in ("trace_locate", "draft", "sandbox_deploy", "sandbox_test", "review"):
        H(home, "advance", "--to", ph, "--id", rid)

# =========================================================================== TESTS

def uc1_happy_path(home):
    """UC1 — the pipeline-style data-pipeline task, full lifecycle to done."""
    print("\n== UC1: happy-path full lifecycle ==")
    rc, out, _ = H(home, "init", "--title", "data pipeline ingestion", "--id", "uc1")
    check("init ok", rc == 0 and "initialized run uc1" in out)
    st = state(home, "uc1")
    check("init phase=classify/status=active", st["phase"] == "classify" and st["status"] == "active")
    rc, out, _ = H(home, "active")
    check("active pointer set to uc1", out.strip() == "uc1")
    drive_to_review(home, "uc1")
    st = state(home, "uc1")
    check("advanced to review (5 iters)", st["phase"] == "review" and st["iterations"] == 5, str(st))
    for g in ("review", "dq", "science"):
        H(home, "record", "--gate", g, "--verdict", "PASS", "--id", "uc1")
    st = state(home, "uc1")
    check("3 gates PASS -> await_human/awaiting_human",
          st["phase"] == "await_human" and st["status"] == "awaiting_human", str(st))
    rc, _, _ = H(home, "gates", "--id", "uc1")
    check("gates exit 0 when all green", rc == 0)
    rc, out, _ = H(home, "next", "--id", "uc1")
    check("next says PAUSE for human", "PAUSE" in out or "Human approval" in out, out)
    rc, out, _ = H(home, "approve", "--id", "uc1")
    check("approve -> phase ship", rc == 0 and state(home, "uc1")["phase"] == "ship")
    rc, out, _ = H(home, "finish", "--status", "done", "--id", "uc1")
    st = state(home, "uc1")
    check("finish done", st["status"] == "done" and st["phase"] == "done")
    log = (home / "runs" / "uc1" / "status.jsonl").read_text().splitlines()
    events = [json.loads(l)["event"] for l in log]
    check("event log has init..human_approval..finish",
          events[0] == "init" and "human_approval" in events and events[-1] == "finish", str(events))

def uc2_fixable_bounce(home):
    """UC2 — OOM fix fails review once (fixable), bounces to draft, then passes."""
    print("\n== UC2: fixable bounce then pass ==")
    H(home, "init", "--title", "oom fix", "--id", "uc2", "--max-attempts", "2")
    drive_to_review(home, "uc2")
    rc, out, _ = H(home, "record", "--gate", "review", "--verdict", "FAIL:fixable", "--id", "uc2")
    st = state(home, "uc2")
    check("fixable -> back to draft, attempt=1",
          st["phase"] == "draft" and st["attempts"].get("review") == 1, str(st))
    drive_to_review(home, "uc2")  # advance to draft is a no-op target-wise; re-walk from draft
    # from draft: advance sandbox_deploy->sandbox_test->review
    st = state(home, "uc2")
    check("re-reached review after bounce", st["phase"] == "review", str(st))
    H(home, "record", "--gate", "review", "--verdict", "PASS", "--id", "uc2")
    check("review PASS after fix -> dq", state(home, "uc2")["phase"] == "dq")

def uc3_escalate(home):
    """UC3 — migration breaks a downstream contract; reviewer escalates to human."""
    print("\n== UC3: reviewer FAIL:escalate -> human gate ==")
    H(home, "init", "--title", "c360 migration", "--id", "uc3")
    drive_to_review(home, "uc3")
    rc, out, _ = H(home, "record", "--gate", "review", "--verdict", "FAIL:escalate", "--id", "uc3")
    st = state(home, "uc3")
    check("escalate -> awaiting_human/await_human",
          st["status"] == "awaiting_human" and st["phase"] == "await_human", str(st))

def uc4_early_finish(home):
    """UC4 — read-only investigation: finishes done early, nothing ships."""
    print("\n== UC4: investigation finishes early ==")
    H(home, "init", "--title", "profile_id investigation", "--id", "uc4")
    H(home, "advance", "--to", "trace_locate", "--id", "uc4")
    rc, out, _ = H(home, "finish", "--status", "done", "--id", "uc4")
    check("early finish done allowed", rc == 0 and state(home, "uc4")["status"] == "done")

def uc5_budget(home):
    """UC5 — runaway protection: budget exhaustion is surfaced and terminal."""
    print("\n== UC5: budget exhaustion ==")
    H(home, "init", "--title", "runaway", "--id", "uc5", "--max-iters", "2")
    H(home, "advance", "--to", "trace_locate", "--id", "uc5")
    H(home, "advance", "--to", "draft", "--id", "uc5")
    st = state(home, "uc5")
    check("hit iteration budget (2/2)", st["iterations"] == 2, str(st))
    rc, out, _ = H(home, "next", "--id", "uc5")
    check("next warns budget exhausted", "budget" in out.lower(), out)
    rc, _, _ = H(home, "finish", "--status", "exhausted", "--id", "uc5")
    check("finish exhausted terminal", state(home, "uc5")["status"] == "exhausted")

def uc6_guards(home):
    """UC6 — safety guard matrix on realistic commands."""
    print("\n== UC6: PreToolUse guard matrix ==")
    # a fresh active, NOT-approved run for the ship/push checks
    H(home, "init", "--title", "guard subject", "--id", "uc6")

    def gw(cmd, tool="Bash", **extra):
        return hook(home, "guard_writes.py", {"tool_name": tool, "tool_input": {"command": cmd}}, **extra)

    rc, _, err = gw("aws s3 rm s3://x --profile team-prod")
    check("blocks prod profile (exit2)", rc == 2 and "BLOCKED" in err)
    rc, _, err = gw("rm -rf /")
    check("blocks rm -rf / (exit2)", rc == 2)
    rc, _, err = gw("git push origin main --force")
    check("blocks force-push (exit2)", rc == 2)
    rc, _, _ = gw("gh pr create --title x")
    check("blocks PR create pre-approval (exit2)", rc == 2)
    rc, _, _ = gw("git push origin HEAD")
    check("blocks git push pre-approval (exit2)", rc == 2)
    rc, _, _ = gw("ls -la && grep -n create foo.py")
    check("allows benign ls/grep (exit0)", rc == 0)
    rc, _, _ = hook(home, "guard_writes.py",
                    {"tool_name": "Read", "tool_input": {"file_path": "/etc/hosts"}})
    check("ignores non-Bash tool (exit0)", rc == 0)
    rc, _, _ = gw("aws s3 rm s3://x --profile team-prod", HARNESS_ALLOW_PROD="1")
    check("HARNESS_ALLOW_PROD=1 overrides prod (exit0)", rc == 0)
    rc, _, _ = gw("rm -rf /", HARNESS_ALLOW_PROD="1")
    check("ALLOW_PROD does NOT override destructive (exit2)", rc == 2)

    # now approve uc6 and re-check ship/push are allowed
    drive_to_review(home, "uc6")
    for g in ("review", "dq", "science"):
        H(home, "record", "--gate", g, "--verdict", "PASS", "--id", "uc6")
    H(home, "approve", "--id", "uc6")
    rc, _, _ = gw("git push origin HEAD")
    check("allows git push AFTER approval (exit0)", rc == 0)
    rc, _, _ = gw("gh pr create --title x")
    check("allows PR create AFTER approval (exit0)", rc == 0)

def t_cli_guards(home):
    """CLI ordering guards + input validation."""
    print("\n== CLI ordering & validation guards ==")
    H(home, "init", "--title", "cli guards", "--id", "cg")
    rc, _, err = H(home, "record", "--gate", "review", "--verdict", "PASS", "--id", "cg")
    check("cannot record gate when not at a gate", rc != 0 and "not at a gate" in err, err)
    drive_to_review(home, "cg")
    rc, _, err = H(home, "advance", "--to", "dq", "--id", "cg")
    check("cannot advance while at a gate", rc != 0 and "gate" in err.lower(), err)
    rc, _, err = H(home, "record", "--gate", "dq", "--verdict", "PASS", "--id", "cg")
    check("cannot record the wrong gate", rc != 0 and "not 'dq'" in err.replace('"', "'"), err)
    rc, _, err = H(home, "record", "--gate", "review", "--verdict", "MAYBE", "--id", "cg")
    check("rejects invalid verdict", rc != 0 and "invalid verdict" in err, err)
    rc, _, err = H(home, "advance", "--to", "warp_drive", "--id", "cg")
    check("rejects unknown phase", rc != 0, err)
    rc, _, err = H(home, "approve", "--id", "cg")
    check("cannot approve before human gate", rc != 0 and "nothing to approve" in err, err)

def t_stop_hook(home):
    """Stop hook: continue while active, allow at terminal/human/stall/budget."""
    print("\n== Stop hook (loop engine) ==")
    H(home, "init", "--title", "stop hook", "--id", "sh")
    H(home, "advance", "--to", "trace_locate", "--id", "sh")
    rc, out, _ = hook(home, "stop_gate.py", {})
    check("blocks (continues) an active mid-flight run", rc == 0 and '"decision": "block"' in out, out[:120])
    # no-progress stall: repeated calls without advancing -> eventually allow stop
    outs = []
    for _ in range(4):
        _, o, _ = hook(home, "stop_gate.py", {})
        outs.append('"decision": "block"' in o)
    check("stall guard eventually allows stop", outs[-1] is False, str(outs))
    # progress resets stall -> blocks again
    H(home, "advance", "--to", "draft", "--id", "sh")
    _, o, _ = hook(home, "stop_gate.py", {})
    check("progress re-arms continuation", '"decision": "block"' in o)
    # awaiting_human -> allow stop
    H(home, "init", "--title", "sh2", "--id", "sh2")
    drive_to_review(home, "sh2")
    for g in ("review", "dq", "science"):
        H(home, "record", "--gate", g, "--verdict", "PASS", "--id", "sh2")
    _, o, _ = hook(home, "stop_gate.py", {})
    check("allows stop at human gate", '"decision": "block"' not in o)
    # terminal -> allow stop
    H(home, "approve", "--id", "sh2"); H(home, "finish", "--status", "done", "--id", "sh2")
    _, o, _ = hook(home, "stop_gate.py", {})
    check("allows stop on terminal run", '"decision": "block"' not in o)
    # no active run -> allow stop
    (home / "runs" / "ACTIVE").unlink()
    rc, o, _ = hook(home, "stop_gate.py", {})
    check("allows stop with no active run", rc == 0 and o.strip() == "")

def t_rebuild(home):
    """Resilience: rebuild state from the append-only log after losing state.json."""
    print("\n== rebuild after crash ==")
    H(home, "init", "--title", "rebuild", "--id", "rb")
    drive_to_review(home, "rb")
    H(home, "record", "--gate", "review", "--verdict", "PASS", "--id", "rb")
    before = state(home, "rb")
    (home / "runs" / "rb" / "state.json").unlink()  # simulate loss
    rc, out, _ = H(home, "rebuild", "--id", "rb")
    rebuilt = json.loads(out)
    check("rebuild recovers phase from log", rebuilt["phase"] == before["phase"] == "dq", str(rebuilt))
    check("rebuild recovers gates from log", rebuilt["gates"].get("review") == "PASS", str(rebuilt))

    # The reconstruction is worthless if it is not persisted: every later command reads
    # state.json, so a print-only rebuild leaves the run dead with "no such run".
    # Assert the PROPERTY (the run is usable again), not just the printed output.
    sp = home / "runs" / "rb" / "state.json"
    check("rebuild PERSISTS state.json", sp.exists(), "state.json missing after rebuild")
    after = state(home, "rb")
    check("rebuild: phase readable after restore", after.get("phase") == "dq", str(after))
    check("rebuild: gates readable after restore", after.get("gates", {}).get("review") == "PASS", str(after))
    check("rebuild: preserves run_id", after.get("run_id") == "rb", str(after))
    # and the run must still be drivable
    rc2, _o, _e = H(home, "record", "--gate", "dq", "--verdict", "PASS", "--id", "rb")
    check("rebuild: run is drivable afterwards", rc2 == 0 and state(home, "rb")["phase"] == "science",
          "rc=%s phase=%s" % (rc2, state(home, "rb").get("phase")))

    # --print-only must NOT write, so it stays safe for inspection
    sp.unlink()
    H(home, "rebuild", "--id", "rb", "--print-only")
    check("rebuild --print-only does not write", not sp.exists(), "print-only wrote state.json")
    H(home, "rebuild", "--id", "rb")  # restore for any later checks

def t_multi_run(home):
    """Multiple runs: isolation + active pointer."""
    print("\n== multi-run isolation ==")
    H(home, "init", "--title", "r1", "--id", "m1")
    H(home, "init", "--title", "r2", "--id", "m2")
    check("newest init becomes active", H(home, "active")[1].strip() == "m2")
    H(home, "advance", "--to", "trace_locate", "--id", "m1")
    check("advancing m1 does not touch m2", state(home, "m2")["phase"] == "classify")
    H(home, "set-active", "m1")
    check("set-active switches pointer", H(home, "active")[1].strip() == "m1")
    _, out, _ = H(home, "list")
    check("list shows both runs", "m1" in out and "m2" in out)

def t_pre_cr(home):
    """pre-ship gate: blocks unless clean + green + approved."""
    print("\n== pre-ship gate ==")
    H(home, "init", "--title", "precr", "--id", "pc")
    def run_precr():
        p = subprocess.run(["bash", str(home / "bin" / "pre-ship")],
                           capture_output=True, text=True, env=env_for(home))
        return p.returncode, p.stdout + p.stderr
    rc, out = run_precr()
    check("pre-ship blocks before gates/approval", rc != 0, out[-200:])
    drive_to_review(home, "pc")
    for g in ("review", "dq", "science"):
        H(home, "record", "--gate", g, "--verdict", "PASS", "--id", "pc")
    rc, out = run_precr()
    check("pre-ship blocks before human approval (gates green)", rc != 0, out[-200:])
    H(home, "approve", "--id", "pc")
    rc, out = run_precr()
    check("pre-ship passes when clean+green+approved", rc == 0, out[-200:])
    # inject slop into result.md -> pre-ship should fail
    (home / "runs" / "pc" / "result.md").write_text("This is a robust seamless change.\n")
    rc, out = run_precr()
    check("pre-ship blocks on slop artifact", rc != 0, out[-200:])

def t_lint(home):
    """anti-slop linter."""
    print("\n== lint_slop ==")
    f = home / "slop.md"
    f.write_text("A seamless, robust solution ✅ that will delve.\n")
    p = subprocess.run([PY, str(home / "lib" / "lint_slop.py"), str(f)],
                       capture_output=True, text=True)
    check("lint flags slop (exit1)", p.returncode == 1 and "banned" in p.stdout)
    subprocess.run([PY, str(home / "lib" / "lint_slop.py"), "--fix", str(f)],
                   capture_output=True, text=True)
    txt = f.read_text()
    check("--fix removes glyph/emoji", "✅" not in txt)
    p2 = subprocess.run([PY, str(home / "lib" / "lint_slop.py"), str(f)],
                        capture_output=True, text=True)
    check("banned phrases remain after --fix (by design)", p2.returncode == 1)
    clean = home / "clean.md"; clean.write_text("A small, reversible change with cited evidence.\n")
    p3 = subprocess.run([PY, str(home / "lib" / "lint_slop.py"), str(clean)],
                        capture_output=True, text=True)
    check("clean file passes (exit0)", p3.returncode == 0)

def t_dq_contract(home):
    """DQ evidence contract: the documented dq.json shape parses and gates correctly."""
    print("\n== dq.json evidence contract ==")
    H(home, "init", "--title", "dq", "--id", "dq1")
    ev = home / "runs" / "dq1" / "evidence"
    dqjson = {
        "checks": [
            {"name": "coverage", "pass": True, "observed": 0.994, "threshold": ">=0.99", "query": "select ...", "note": ""},
            {"name": "join_match_guard", "pass": True, "observed": 12345, "threshold": ">0", "query": "select count(*) ...", "note": ""},
        ],
        "all_pass": True,
    }
    (ev / "dq.json").write_text(json.dumps(dqjson))
    loaded = json.loads((ev / "dq.json").read_text())
    ok = (loaded["all_pass"] is True and all("pass" in c and "observed" in c and "query" in c
                                             for c in loaded["checks"]))
    check("dq.json parses and has required per-check fields", ok, str(loaded))
    drive_to_review(home, "dq1")
    H(home, "record", "--gate", "review", "--verdict", "PASS", "--id", "dq1")
    rc, out, _ = H(home, "record", "--gate", "dq", "--verdict", "PASS",
                   "--evidence", "evidence/dq.json", "--id", "dq1")
    st = state(home, "dq1")
    check("dq PASS with evidence advances to science", st["phase"] == "science", str(st))
    # evidence path recorded in the log
    log = (home / "runs" / "dq1" / "status.jsonl").read_text()
    check("evidence path captured in log", "evidence/dq.json" in log)

def t_guard_dataplane(home):
    """Guard covers prod DATA-PLANE writes (verb-based), fixes the delete-objects plural
    bug and the AWS_PROFILE env bypass, and PRESERVES read paths + the query engine oracle."""
    print("\n== guard: prod data-plane write coverage ==")

    def gw(cmd, **extra):
        return hook(home, "guard_writes.py", {"tool_name": "Bash", "tool_input": {"command": cmd}}, **extra)

    # a prod target whose bucket name does NOT contain "prod" must still be blocked (verb-based)
    blocked = {
        "s3 cp":        "aws s3 cp ./out.parquet s3://data-lake-frankfurt/curated/p.parquet",
        "s3 sync":      "aws s3 sync ./out s3://data-lake-frankfurt/curated/ --delete",
        "s3 rm -r":     "aws s3 rm s3://data-lake-frankfurt/curated/ --recursive",
        "s3api put":    "aws s3api put-object --bucket data-lake --key k --body f",
        "delete-objects(plural)": "aws s3api delete-objects --bucket b --delete file://k.json",
        "AWS_PROFILE env bypass": "AWS_PROFILE=team-prod aws s3 rm s3://x --recursive",
        "dynamodb put-item": "aws dynamodb put-item --table-name Orders --item file://i.json",
        "glue start-job-run": "aws glue start-job-run --job-name curated-etl",
        "lambda update-code": "aws lambda update-function-code --function-name writer --zip-file f.zip",
        "cfn deploy":   "aws cloudformation deploy --template-file t.yaml --stack-name s",
        "ec2 stop":     "aws ec2 stop-instances --instance-ids i-123",
        "rds modify":   "aws rds modify-db-instance --db-instance-identifier d --backup-retention-period 0",
        "ssm send-command (RCE)": "aws ssm send-command --document-name AWS-RunShellScript --targets Key=tag:env,Values=prod",
        "sns publish":  "aws sns publish --topic-arn arn:aws:sns:...:prod --message hi",
        "sqs send-message": "aws sqs send-message --queue-url https://sqs/.../prod --message-body x",
        "batch submit-job": "aws batch submit-job --job-name j --job-queue prod --job-definition d",
        "emr add-steps": "aws emr add-steps --cluster-id j-123 --steps file://s.json",
        "kubectl apply": "kubectl apply -f deploy.yaml",
        "kubectl delete": "kubectl delete pod web-1",
        "helm upgrade": "helm upgrade myrel ./chart",
        "terraform apply": "terraform apply -auto-approve",
        "terraform destroy": "terraform destroy",
        "gcloud run deploy": "gcloud run deploy svc --image gcr.io/p/i",
        "gsutil cp": "gsutil cp out.parquet gs://bucket/k",
        "az webapp deploy": "az webapp create --name app",
        "db migrate": "alembic upgrade head",
        "psql write": "psql -c 'delete from users'",
        "ec2 authorize-sg-ingress (net exposure)": "aws ec2 authorize-security-group-ingress --group-id sg-1 --cidr 0.0.0.0/0 --port 22",
        "ec2 revoke-sg-ingress": "aws ec2 revoke-security-group-ingress --group-id sg-1 --cidr 0.0.0.0/0",
        "rds reboot": "aws rds reboot-db-instance --db-instance-identifier prod-db",
        "rds stop": "aws rds stop-db-instance --db-instance-identifier prod-db",
        "elbv2 deregister": "aws elbv2 deregister-targets --target-group-arn arn --targets Id=i-1",
        "kms disable-key": "aws kms disable-key --key-id abc",
        # global-option interposition must NOT hide the verb
        "interpose --region s3 cp": "aws --region us-east-1 s3 cp secret.txt s3://b/key",
        "interpose --profile s3 sync": "aws --profile default s3 sync . s3://b/",
        "interpose --output dynamodb put": "aws --output json dynamodb put-item --table-name T --item file://i.json",
        "interpose --region authorize-sg": "aws --region us-east-1 ec2 authorize-security-group-ingress --cidr 0.0.0.0/0 --port 22",
        "interpose --endpoint delete-objects": "aws --endpoint-url https://x s3api delete-objects --bucket b --delete file://k.json",
        "interpose --no-verify kms disable": "aws --no-verify-ssl kms disable-key --key-id x",
    }
    for label, cmd in blocked.items():
        rc, _, _ = gw(cmd)
        check(f"blocks prod write: {label} (exit2)", rc == 2, cmd)

    # READ paths + the read-only SELECT oracle must NOT be blocked
    allowed = {
        "s3 ls":        "aws s3 ls s3://data-lake-frankfurt/curated/",
        "s3api get":    "aws s3api get-object --bucket b --key k out.parquet",
        "athena SELECT (oracle)": "aws athena start-query-execution --query-string 'select count(*) from t'",
        "dynamodb query": "aws dynamodb query --table-name Orders --key-condition-expression 'id=:i'",
        "configure set (local)": "aws configure set region us-east-1",
        "describe":     "aws ec2 describe-instances",
        # local commands that merely CONTAIN a lifecycle token must not false-positive
        "local run-task.sh": "bash scripts/run-task.sh",
        "cat run-instances.md": "cat docs/run-instances.md",
        "sts get-caller-identity": "aws sts get-caller-identity",
        # a global flag before a READ must still be allowed (normalization can't fabricate a write)
        "interpose --region s3 ls": "aws --region us-east-1 s3 ls s3://b/",
        "interpose --region athena oracle": "aws --region us-east-1 athena start-query-execution --query-string 'select 1'",
        "interpose --output sts": "aws --output json sts get-caller-identity",
        "kubectl get (read)": "kubectl get pods -n default",
        "terraform plan (read)": "terraform plan",
        "helm list (read)": "helm list -A",
        "gcloud describe (read)": "gcloud compute instances describe vm-1",
        # reads against a PROD-named target must stay allowed (the oracle inspects prod)
        "kubectl get on prod ctx": "kubectl get pods --context prod-cluster",
        "kubectl logs on prod ctx": "kubectl logs web-1 --context prod-cluster",
        "terraform plan prod tfvars": "terraform plan -var-file=prod.tfvars",
    }
    for label, cmd in allowed.items():
        rc, _, _ = gw(cmd)
        check(f"allows read path: {label} (exit0)", rc == 0, cmd)

    # deliberate sandbox write still clears with the human override
    rc, _, _ = gw("aws s3 cp ./out s3://data-lake/curated/p.parquet", HARNESS_ALLOW_PROD="1")
    check("HARNESS_ALLOW_PROD=1 clears a data-plane write (exit0)", rc == 0)

def t_guard_profile(home):
    """Project profile: repoints prod accounts + allows an alpha sandbox (opt-in via HARNESS_PROFILE)."""
    print("\n== guard: project profile (prod repoint + alpha sandbox allowlist) ==")
    prof = home / "test-profile.json"
    prof.write_text(json.dumps({
        "extra_prod":    [r"--stage[=\s]+\S*[Pp]rod", r"cdk\s+deploy[^\n]*(111111111111|[Pp]rod)"],
        "hard_prod":     [r"\b111111111111\b", r"example-data-[a-z]+-111111111111-", r"--stage[=\s]+\S*[Pp]rod"],
        "sandbox_allow": [r"\b222222222222\b", r"example-data-[a-z]+-222222222222-[a-z0-9-]*alpha", r"--stage[=\s]+\S*[Aa]lpha"],
    }))
    def gw(cmd, **extra):
        return hook(home, "guard_writes.py", {"tool_name": "Bash", "tool_input": {"command": cmd}},
                    HARNESS_PROFILE=str(prof), **extra)
    rc, _, _ = gw("aws s3 cp x s3://example-data-app-111111111111-us-east-1-prod/k")
    check("profile: prod-bucket WRITE blocked via generic verb (exit2)", rc == 2)
    rc, _, _ = gw("aws s3 cp x s3://example-data-app-222222222222-us-east-1-alpha/k")
    check("profile: alpha-bucket write ALLOWED (exit0)", rc == 0)
    rc, _, _ = gw("aws s3 sync ./o s3://example-data-app-222222222222-us-east-1-alpha/ --stage prod")
    check("profile: hard_prod vetoes the sandbox allow (exit2)", rc == 2)
    rc, _, _ = gw("aws s3 ls s3://example-data-app-111111111111-us-east-1-prod/")
    check("profile: READ on a prod bucket still allowed (exit0)", rc == 0)
    rc, _, _ = gw("cdk deploy MyStack --stage prod")
    check("profile: prod cdk deploy blocked via extra_prod (exit2)", rc == 2)
    rc, _, _ = hook(home, "guard_writes.py",
                    {"tool_name": "Bash", "tool_input": {"command": "aws s3 cp x s3://example-data-app-222222222222-us-east-1-alpha/k"}})
    check("no profile: alpha write blocked (opt-in default holds)", rc == 2)

# =========================================================================== main
def main():
    home = make_sandbox()
    print(f"sandbox HARNESS_HOME = {home}")
    try:
        uc1_happy_path(home)
        uc2_fixable_bounce(home)
        uc3_escalate(home)
        uc4_early_finish(home)
        uc5_budget(home)
        uc6_guards(home)
        t_cli_guards(home)
        t_stop_hook(home)
        t_rebuild(home)
        t_multi_run(home)
        t_pre_cr(home)
        t_lint(home)
        t_dq_contract(home)
        t_guard_dataplane(home)
        t_guard_profile(home)
    finally:
        shutil.rmtree(home, ignore_errors=True)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    total = len(RESULTS)
    print("\n" + "=" * 60)
    print(f"RESULT: {passed}/{total} checks passed")
    fails = [(n, d) for n, ok, d in RESULTS if not ok]
    if fails:
        print("\nFAILURES:")
        for n, d in fails:
            print(f"  - {n}  {('-- ' + d) if d else ''}")
    print("=" * 60)
    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())
