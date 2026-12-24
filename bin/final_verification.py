"""Final-state verification for wf (as of 2026-11-05).

Receipts are auditable local evidence, not proof against a dishonest caller.
Git content identity excludes ignored untracked files; dirty submodules are refused.
"""
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import stat
import subprocess
import tempfile

CHECKS = {"syntax", "format", "lint", "types", "tests"}
RULES = {"repository", "team", "preferences", "learnings"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def meaningful(value):
    return isinstance(value, str) and len(value.strip()) >= 3


def digest(path):
    path = Path(path)
    require(stat.S_ISREG(path.stat().st_mode), "not a regular file: %s" % path)
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git(repo, *args, env=None):
    clean = dict(os.environ)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
        clean.pop(key, None)
    clean.update(env or {})
    result = subprocess.run(["git", "-C", str(repo), *args], env=clean,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    require(result.returncode == 0, "git %s failed: %s" %
            (args[0], result.stderr.decode(errors="replace").strip()))
    return result.stdout


def repository(path):
    root = Path(path).resolve()
    require(root.is_dir(), "repository does not exist")
    require(Path(os.fsdecode(git(root, "rev-parse", "--show-toplevel")).strip()).resolve() == root,
            "--repo must be the worktree root, not a subdirectory")
    return root


def common_dir(repo):
    return str(Path(os.fsdecode(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")).strip()).resolve())


def snapshot(repo):
    repo = repository(repo)
    # Temporary index: never stage anything in the user's real index. write-tree
    # is content-based, so commits/amended messages alone do not invalidate tests.
    entries = git(repo, "ls-files", "--stage", "-z").split(b"\0")
    for entry in entries:
        if entry.startswith(b"160000 "):
            name = os.fsdecode(entry.split(b"\t", 1)[1])
            sub = repo / name
            # A fresh worktree may have no initialized submodule. Never let git
            # search upward from an empty directory and inspect the parent repo.
            if (sub / ".git").exists():
                require(not git(sub, "status", "--porcelain", "--untracked-files=all"),
                        "dirty submodule is unsupported: %s" % name)
    with tempfile.TemporaryDirectory(prefix="wf-index-") as temp:
        env = {"GIT_INDEX_FILE": str(Path(temp) / "index")}
        # Empty index + add captures the current files, including unborn repos.
        git(repo, "read-tree", "--empty", env=env)
        # Seed tracked paths from the real index, including tracked ignored files.
        index = git(repo, "ls-files", "--stage", "-z")
        if index:
            # read-tree HEAD is insufficient for newly staged ignored paths.
            clean = dict(os.environ)
            for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR"):
                clean.pop(key, None)
            clean.update(env)
            result = subprocess.run(["git", "-C", str(repo), "update-index", "-z", "--index-info"],
                                    input=index, env=clean, capture_output=True, timeout=120)
            require(result.returncode == 0, "cannot seed temporary index")
        git(repo, "add", "--all", "--", ".", env=env)
        tree = git(repo, "write-tree", env=env).decode().strip()
    return {"repo": str(repo), "common_dir": common_dir(repo), "tree": tree}


def resolve_base(repo, value):
    require(isinstance(value, str) and value and not value.startswith("-"), "supply the change's explicit diff base commit")
    return git(repo, "rev-parse", "--verify", "--end-of-options", value + "^{commit}").decode().strip()


def required_sources(repo, config, harness, base="HEAD", tree=None):
    sources = {}
    global_home = Path(os.environ.get("ACTIVITY_GLOBAL", str(Path(harness) / "activity/global")))
    preference_paths = [global_home / "PREFERENCES.md",
                        Path(os.environ.get("ACTIVITY_INGRAIN_TARGET", str(global_home / "INGRAINED.md")))]
    for path in preference_paths:
        if path.is_file():
            sources[str(path.resolve())] = "preferences"
    # The explicit change base includes already committed feature work. Worktree
    # changes alone silently omit nested rules after the implementer commits.
    base = resolve_base(repo, base)
    tree = tree or snapshot(repo)["tree"]
    # Both sides of a rename have applicable directory rules.
    names = git(repo, "diff", "--no-renames", "--name-only", "-z", base, tree, "--")
    names += git(repo, "diff", "--cached", "--no-renames", "--name-only", "-z", base, "--")
    dirs = {repo}
    workspace = Path(config["_path"]).resolve().parent if config.get("_path") else repo
    if workspace in repo.parents:
        for parent in repo.parents:
            dirs.add(parent)
            if parent == workspace:
                break
    for raw in names.split(b"\0"):
        if not raw:
            continue
        path = repo / os.fsdecode(raw)
        dirs.update(p for p in path.parents if p == repo or repo in p.parents)
    for directory in dirs:
        for name in ("AGENTS.md", "CLAUDE.md"):
            path = directory / name
            if path.is_file():
                sources[str(path.resolve())] = "repository"
    for entry in (config.get("repos") or {}).values():
        configured = entry.get("path") if isinstance(entry, dict) else entry
        if not isinstance(configured, str) or not Path(configured).is_dir():
            continue
        try:
            configured_common = common_dir(configured)
        except ValueError:
            continue  # Unrelated, non-Git directories are not this repository.
        if configured_common != common_dir(repo):
            continue
        for key in ("team_rules", "pr_checklist", "reviewer_traps", "knowledge", "misses"):
            values = config.get(key) or []
            require(isinstance(values, (str, list)), "configured %s must be a path or path list" % key)
            for value in ([values] if isinstance(values, str) else values):
                require(isinstance(value, str), "configured %s contains a non-string path" % key)
                path = Path(value.split("#", 1)[0]).resolve()
                require(path.is_file(), "configured rule source missing: %s" % path)
                sources[str(path)] = "learnings" if key in ("knowledge", "misses") else "team"
    return sources


def validate_manifest(data, sources):
    require(isinstance(data, dict), "manifest must be an object")
    checks = data.get("checks")
    require(isinstance(checks, list) and len(checks) == len(CHECKS), "declare exactly five check categories")
    require(all(isinstance(row, dict) for row in checks), "check rows must be objects")
    require({row.get("category") for row in checks} == CHECKS, "required checks: syntax, format, lint, types, tests")
    for row in checks:
        if row.get("status") == "na":
            require(meaningful(row.get("reason")) and not row.get("argv"), "n.a. checks need a reason and no argv")
        else:
            require(row.get("status") in (None, "pass"), "check status must be pass or na")
            argv = row.get("argv")
            require(isinstance(argv, list) and argv and all(isinstance(x, str) and x and "\0" not in x for x in argv),
                    "checks require a nonempty argv list, not a shell string")
            timeout = row.get("timeout_seconds", 300)
            require(type(timeout) in (int, float) and math.isfinite(timeout) and 0 < timeout <= 3600,
                    "timeout_seconds must be finite and between 0 and 3600")
    rules = data.get("rules")
    require(isinstance(rules, list) and rules and all(isinstance(row, dict) for row in rules), "rules must be nonempty objects")
    require({row.get("category") for row in rules} == RULES, "cover repository, team, preferences and learnings")
    covered = set()
    for row in rules:
        require(meaningful(row.get("rule")), "each rule needs its description")
        require(row.get("status") in ("pass", "na"), "rule failures block; use an explicit wf override only with human acceptance")
        source = row.get("source")
        if source is not None:
            require(isinstance(source, str) and Path(source).is_absolute(), "rule source must be an absolute path")
            source = str(Path(source).resolve())
            require(Path(source).is_file(), "rule source missing: %s" % source)
            covered.add(source)
            if source in sources:
                require(row["category"] == sources[source], "wrong category for rule source: %s" % source)
        if row["status"] == "pass":
            require(source is not None and meaningful(row.get("evidence")), "passing rules need a source and concrete evidence")
        else:
            require(meaningful(row.get("reason")), "n.a. rules need a reason")
    require(not (set(sources) - covered), "missing rule sources: %s" % ", ".join(sorted(set(sources) - covered)))


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def run_checks(state, repo, manifest_path, output, config, harness):
    require(state.get("status") == "active" and state.get("tier") in ("T2", "T3"), "requires an active T2/T3 run")
    repo = repository(repo)
    output = Path(output).resolve()
    require(output != repo and repo not in output.parents, "output must be outside the worktree")
    data = json.loads(Path(manifest_path).read_text())
    require(isinstance(data, dict), "manifest must be an object")
    base = resolve_base(repo, data.get("base"))
    before = snapshot(repo)
    sources = required_sources(repo, config, harness, base, before["tree"])
    validate_manifest(data, sources)
    source_paths = {str(Path(row["source"]).resolve()) for row in data["rules"] if row.get("source")}
    source_hashes = {path: digest(path) for path in sorted(source_paths)}
    started = timestamp()
    output.mkdir(parents=True, exist_ok=False)
    results = []
    for row in data["checks"]:
        item = dict(row)
        if row.get("status") != "na":
            log = output / (row["category"] + ".log")
            with log.open("wb") as stream:
                try:
                    proc = subprocess.Popen(row["argv"], cwd=repo, stdout=stream, stderr=subprocess.STDOUT,
                                            start_new_session=True)
                    try:
                        proc.wait(timeout=row.get("timeout_seconds", 300))
                    except subprocess.TimeoutExpired:
                        os.killpg(proc.pid, signal.SIGKILL)
                        proc.wait()
                        item["timed_out"] = True
                    item["exit_code"] = proc.returncode
                except OSError as exc:
                    stream.write(str(exc).encode())
                    item["exit_code"] = 127
            item.update(status="pass" if item["exit_code"] == 0 and not item.get("timed_out") else "fail",
                        log=str(log), sha256=digest(log))
        results.append(item)
    after = snapshot(repo)
    receipt = dict(version=1, run_id=state.get("run_id") or state["started_at"], workflow=state["workflow"],
                   started_at=started, finished_at=timestamp(), snapshot=before, base=base,
                   sources=source_hashes, checks=results, rules=data["rules"])
    receipt["unchanged"] = before == after and all(digest(path) == sha for path, sha in source_hashes.items())
    path = output / "receipt.json"
    path.write_text(json.dumps(receipt, indent=2) + "\n")
    require(receipt["unchanged"], "code/rules changed during checks; use check-only commands, inspect git status, fix/ignore generated artifacts, then rerun. Receipt: %s" % path)
    require(all(row["status"] in ("pass", "na") for row in results), "checks failed; inspect logs and rerun, or request an explicit human override. Receipt: %s" % path)
    return str(path)


def validate_receipt(path, state, config, harness):
    path = Path(path).resolve()
    require(path.stat().st_size <= 4 * 1024 * 1024, "receipt exceeds 4 MiB")
    require(stat.S_ISREG(path.stat().st_mode), "receipt must be a regular file")
    data = json.loads(path.read_text())
    require(isinstance(data, dict) and data.get("version") == 1, "unsupported final-verification receipt")
    require(data.get("run_id") == (state.get("run_id") or state["started_at"]) and data.get("workflow") == state["workflow"],
            "final-verification receipt belongs to another run")
    snap = data.get("snapshot")
    require(isinstance(snap, dict) and isinstance(snap.get("repo"), str), "receipt lacks repository snapshot")
    repo = repository(snap["repo"])
    require(repo not in path.parents, "receipt must be outside worktree")
    isolation = state.get("evidence", {}).get("isolate", {})
    if isolation.get("kind") == "worktree":
        require(Path(isolation["path"]).resolve() == repo, "receipt is for the wrong isolated worktree")
    require(all(isinstance(data.get(key), str) for key in ("started_at", "finished_at")), "receipt timestamps must be ISO strings")
    start = dt.datetime.fromisoformat(data["started_at"].replace("Z", "+00:00"))
    finish = dt.datetime.fromisoformat(data["finished_at"].replace("Z", "+00:00"))
    run_start = dt.datetime.fromisoformat(state["started_at"].replace("Z", "+00:00"))
    require(run_start <= start <= finish <= dt.datetime.now(dt.timezone.utc), "receipt timestamps are invalid")
    require(data.get("unchanged") is True and snapshot(repo) == snap, "checked code is stale; rerun final verification")
    base = resolve_base(repo, data.get("base"))
    validate_manifest(data, required_sources(repo, config, harness, base, snap["tree"]))
    sources = data.get("sources")
    require(isinstance(sources, dict), "receipt lacks rule-source hashes")
    expected = {str(Path(row["source"]).resolve()) for row in data["rules"] if row.get("source")}
    require(set(sources) == expected, "rule-source hashes are incomplete")
    require(all(digest(source) == sha for source, sha in sources.items()), "rule sources changed; rerun final verification")
    for row in data["checks"]:
        if row.get("status") == "na":
            continue
        require(type(row.get("exit_code")) is int and row["exit_code"] == 0 and not row.get("timed_out"), "check failed or has no exit status")
        log = Path(row["log"]).resolve()
        require(log.parent == path.parent and digest(log) == row.get("sha256"), "check log missing/changed or outside receipt directory")
    return dict(kind="final-verification", path=str(path), sha256=digest(path), snapshot=snap)
