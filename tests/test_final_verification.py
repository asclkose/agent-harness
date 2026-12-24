#!/usr/bin/env python3
"""Isolated final-state evidence regressions; no real workflow or index is edited."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fv", ROOT / "bin/final_verification.py")
fv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fv)


def command(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], stderr=subprocess.DEVNULL)


def init(repo):
    repo.mkdir()
    command(repo, "init", "-q")
    command(repo, "config", "user.name", "Fixture")
    command(repo, "config", "user.email", "fixture@example.invalid")
    (repo / "code.py").write_text("VALUE = 1\n")
    command(repo, "add", ".")
    command(repo, "commit", "-qm", "initial")


def manifest(repo, config, harness):
    rules = [{"category": cat, "source": path, "rule": "Read complete source and apply relevant rules",
              "status": "na", "reason": "Synthetic isolated fixture, not real conformance evidence"}
             for path, cat in fv.required_sources(repo, config, harness).items()]
    present = {row["category"] for row in rules}
    rules += [{"category": cat, "source": None, "rule": "No applicable source in fixture", "status": "na",
               "reason": "Synthetic isolated fixture"} for cat in sorted(fv.RULES - present)]
    return {"base": command(repo, "rev-parse", "HEAD").decode().strip(),
            "checks": [{"category": cat, "argv": [sys.executable, "-c", "print('checked')"]} for cat in sorted(fv.CHECKS)],
            "rules": rules}


class FinalVerification(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        os.environ.pop("ACTIVITY_GLOBAL", None)
        os.environ.pop("ACTIVITY_INGRAIN_TARGET", None)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.repo = self.home / "repo"
        init(self.repo)
        self.harness = self.home / "harness"
        prefs = self.harness / "activity/global"
        prefs.mkdir(parents=True)
        (prefs / "PREFERENCES.md").write_text("Prefer correctness.\n")
        self.state = {"workflow": "implement", "tier": "T2", "status": "active", "run_id": str(uuid.uuid4()),
                      "started_at": dt.datetime.now(dt.timezone.utc).isoformat(), "evidence": {}}
        self.data = manifest(self.repo, {}, self.harness)
        self.number = 0

    def run_checks(self, data=None):
        self.number += 1
        path = self.home / "manifest.json"
        path.write_text(json.dumps(self.data if data is None else data))
        return Path(fv.run_checks(self.state, self.repo, path, self.home / ("out%d" % self.number), {}, self.harness))

    def validate(self, path):
        return fv.validate_receipt(path, self.state, {}, self.harness)

    def test_real_commands_and_receipt(self):
        path = self.run_checks()
        self.assertEqual(self.validate(path)["kind"], "final-verification")
        data = json.loads(path.read_text())
        self.assertTrue(all(row["exit_code"] == 0 for row in data["checks"]))
        self.assertEqual((path.parent / "syntax.log").read_text(), "checked\n")

    def test_snapshot_preserves_index_and_commit_metadata(self):
        index = self.repo / ".git/index"
        original = index.read_bytes()
        before = fv.snapshot(self.repo)
        self.assertEqual(index.read_bytes(), original)
        command(self.repo, "commit", "--amend", "-qm", "new message")
        self.assertEqual(fv.snapshot(self.repo), before)

    def test_content_commit_keeps_identity(self):
        (self.repo / "code.py").write_text("VALUE = 2\n")
        before = fv.snapshot(self.repo)
        command(self.repo, "add", ".")
        command(self.repo, "commit", "-qm", "changed")
        self.assertEqual(fv.snapshot(self.repo), before)

    def test_tracked_untracked_and_staged_ignored(self):
        base = fv.snapshot(self.repo)
        (self.repo / "code.py").write_text("VALUE = 2\n")
        self.assertNotEqual(base, fv.snapshot(self.repo))
        command(self.repo, "checkout", "--", "code.py")
        extra = self.repo / "extra"
        extra.write_text("new")
        self.assertNotEqual(base, fv.snapshot(self.repo))
        extra.unlink()
        (self.repo / ".gitignore").write_text("ignored\n")
        ignored = self.repo / "ignored"
        ignored.write_text("one")
        command(self.repo, "add", "-f", "ignored")
        before = fv.snapshot(self.repo)
        ignored.write_text("two")
        self.assertNotEqual(before, fv.snapshot(self.repo))

    def test_nonzero_and_timeout(self):
        for argv, timeout in [([sys.executable, "-c", "raise SystemExit(3)"], 30),
                              ([sys.executable, "-c", "import time; time.sleep(2)"], .05)]:
            with self.subTest(argv=argv):
                self.data["checks"][0].update(argv=argv, timeout_seconds=timeout)
                with self.assertRaisesRegex(ValueError, "checks failed"):
                    self.run_checks()

    def test_mutating_check_rejected(self):
        self.data["checks"][0]["argv"] = [sys.executable, "-c", "from pathlib import Path; Path('code.py').write_text('changed')"]
        with self.assertRaisesRegex(ValueError, "changed during"):
            self.run_checks()

    def test_generated_artifact_rejected(self):
        self.data["checks"][0]["argv"] = [sys.executable, "-c", "from pathlib import Path; Path('coverage.out').write_text('generated')"]
        with self.assertRaisesRegex(ValueError, "changed during"):
            self.run_checks()

    def test_manifest_categories_and_reasons(self):
        self.data["checks"].pop()
        with self.assertRaises(ValueError):
            self.run_checks()
        self.data = manifest(self.repo, {}, self.harness)
        self.data["checks"][0] = {"category": self.data["checks"][0]["category"], "status": "na", "reason": ""}
        with self.assertRaises(ValueError):
            self.run_checks()

    def test_na_is_explicit(self):
        self.data["checks"][0] = {"category": self.data["checks"][0]["category"], "status": "na", "reason": "No applicable checker"}
        self.validate(self.run_checks())

    def test_missing_rule_source(self):
        self.data["rules"] = [row for row in self.data["rules"] if not row.get("source")]
        self.data["rules"].append({"category": "preferences", "source": None, "rule": "Skip preferences", "status": "na", "reason": "Not read"})
        with self.assertRaisesRegex(ValueError, "missing rule sources"):
            self.run_checks()

    def test_nested_rules_discovered(self):
        nested = self.repo / "nested"
        nested.mkdir()
        (nested / "AGENTS.md").write_text("Nested rules")
        (nested / "new.py").write_text("pass")
        self.assertIn(str(nested / "AGENTS.md"), fv.required_sources(self.repo, {}, self.harness))

    def test_committed_nested_rules_use_change_base(self):
        nested = self.repo / "pkg"
        nested.mkdir()
        (nested / "AGENTS.md").write_text("Do not duplicate helpers")
        (nested / "code.py").write_text("VALUE = 1")
        command(self.repo, "add", ".")
        command(self.repo, "commit", "-qm", "base rules")
        base = command(self.repo, "rev-parse", "HEAD").decode().strip()
        (nested / "code.py").write_text("VALUE = 2")
        command(self.repo, "commit", "-qam", "feature change")
        sources = fv.required_sources(self.repo, {}, self.harness, base)
        self.assertIn(str(nested / "AGENTS.md"), sources)
        self.data["base"] = base
        with self.assertRaisesRegex(ValueError, "missing rule sources"):
            self.run_checks()

    def test_uninitialized_submodule_does_not_read_parent(self):
        sub = self.home / "sub"
        init(sub)
        command(self.repo, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "sub")
        command(self.repo, "commit", "-qam", "submodule")
        clone = self.home / "clone"
        subprocess.check_call(["git", "clone", "-q", str(self.repo), str(clone)])
        before = fv.snapshot(clone)
        (clone / "code.py").write_text("VALUE = 2")
        self.assertNotEqual(before, fv.snapshot(clone))

    def test_malformed_timestamps_and_config(self):
        path = self.run_checks()
        original = json.loads(path.read_text())
        for value in (None, 5, [], {}):
            data = dict(original, started_at=value)
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "timestamps"):
                self.validate(path)
        with self.assertRaisesRegex(ValueError, "non-string"):
            fv.required_sources(self.repo, {"repos": {"x": str(self.repo)}, "team_rules": [{}]}, self.harness)
        unrelated = self.home / "notgit"
        unrelated.mkdir()
        fv.required_sources(self.repo, {"repos": {"x": str(unrelated), "bad": []}}, self.harness)

    def test_stale_code_rules_logs_and_wrong_run(self):
        for mutation in ("code", "rules", "logs", "run"):
            with self.subTest(mutation=mutation):
                path = self.run_checks()
                if mutation == "code":
                    (self.repo / "code.py").write_text("VALUE = 99\n")
                elif mutation == "rules":
                    (self.harness / "activity/global/PREFERENCES.md").write_text("Changed preferences")
                elif mutation == "logs":
                    (path.parent / "syntax.log").write_text("forged")
                else:
                    self.state["run_id"] = str(uuid.uuid4())
                with self.assertRaises(ValueError):
                    self.validate(path)

    def test_wrong_worktree(self):
        path = self.run_checks()
        self.state["evidence"]["isolate"] = {"kind": "worktree", "path": str(self.home / "wrong")}
        with self.assertRaisesRegex(ValueError, "wrong isolated worktree"):
            self.validate(path)

    def test_output_in_worktree_refused(self):
        path = self.home / "manifest.json"
        path.write_text(json.dumps(self.data))
        with self.assertRaisesRegex(ValueError, "outside"):
            fv.run_checks(self.state, self.repo, path, self.repo / "out", {}, self.harness)

    def test_cli_stale_pass_rewinds_and_old_runs_exempt(self):
        state_home = self.home / "state"
        state_home.mkdir()
        self.state.update(phase="final_verify", phase_index=0, phases=["final_verify", "pr", "report"])
        path = self.run_checks()
        # CLI reads the real global prefs, so prepare a matching receipt.
        self.data = manifest(self.repo, {}, ROOT)
        source = self.home / "manifest-cli.json"
        source.write_text(json.dumps(self.data))
        path = fv.run_checks(self.state, self.repo, source, self.home / "cli-out", {}, ROOT)
        statefile = state_home / "state.json"
        statefile.write_text(json.dumps(self.state))
        env = dict(os.environ, WF_HOME=str(state_home), HARNESS_CONFIG=str(self.home / "missing"),
                   WF_DEFS=str(ROOT / "workflows"))
        def cli(*args):
            result = subprocess.run([str(ROOT / "bin/wf"), *args], env=env, text=True, capture_output=True)
            self.assertNotIn("Traceback", result.stderr)
            return result
        accepted = cli("pass", "--evidence", path)
        self.assertEqual(accepted.returncode, 0, accepted.stdout + accepted.stderr)
        (self.repo / "new.py").write_text("new code")
        result = cli("pass", "--json")
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertEqual(json.loads(statefile.read_text())["phase"], "final_verify")
        # Frozen pre-feature run does not silently acquire a new gate.
        old = dict(self.state, phase="pr", phase_index=0, phases=["pr", "report"])
        statefile.write_text(json.dumps(old))
        self.assertEqual(cli("pass").returncode, 0)
        self.assertEqual(json.loads(statefile.read_text())["phase"], "report")
        old.pop("phases")
        old.pop("tier")
        statefile.write_text(json.dumps(old))
        self.assertEqual(cli("pass").returncode, 0)
        self.assertEqual(json.loads(statefile.read_text())["phase"], "report")
        # Malformed receipts fail cleanly, including deeply nested JSON.
        statefile.write_text(json.dumps(self.state))
        bad = self.home / "bad.json"
        good = json.loads(Path(path).read_text())
        for payload in (json.dumps(dict(good, started_at=None)), "[" * 3000 + "]" * 3000):
            bad.write_text(payload)
            self.assertEqual(cli("pass", "--evidence", str(bad)).returncode, 4)

    def test_skip_worktree_nested_rule_discovery(self):
        nested = self.repo / "nested"
        nested.mkdir()
        (nested / "AGENTS.md").write_text("Nested rules")
        (nested / "code.py").write_text("VALUE = 1")
        command(self.repo, "add", ".")
        command(self.repo, "commit", "-qm", "nested")
        command(self.repo, "update-index", "--skip-worktree", "nested/code.py")
        (nested / "code.py").write_text("VALUE = 2")
        self.assertIn(str(nested / "AGENTS.md"), fv.required_sources(self.repo, {}, self.harness))

    def test_sparse_checkout_preserves_missing_paths_and_index(self):
        for folder in ("included", "excluded"):
            directory = self.repo / folder
            directory.mkdir()
            (directory / "code.py").write_text("VALUE = 1")
        command(self.repo, "add", ".")
        command(self.repo, "commit", "-qm", "sparse base")
        before = fv.snapshot(self.repo)
        command(self.repo, "sparse-checkout", "set", "--cone", "included")
        index = (self.repo / ".git/index").read_bytes()
        self.assertEqual(fv.snapshot(self.repo), before)
        self.assertEqual((self.repo / ".git/index").read_bytes(), index)

    def test_active_preference_overrides_are_bound(self):
        active = self.home / "active"
        active.mkdir()
        prefs = active / "PREFERENCES.md"
        ingrained = self.home / "active-ingrained.md"
        prefs.write_text("Active preferences")
        ingrained.write_text("Active learned rules")
        with patch.dict(os.environ, ACTIVITY_GLOBAL=str(active), ACTIVITY_INGRAIN_TARGET=str(ingrained)):
            self.data = manifest(self.repo, {}, self.harness)
            path = self.run_checks()
            hashes = json.loads(path.read_text())["sources"]
            self.assertIn(str(prefs), hashes)
            self.assertIn(str(ingrained), hashes)
            prefs.write_text("New active preferences")
            with self.assertRaisesRegex(ValueError, "rule sources changed"):
                self.validate(path)

    def test_committed_rename_discovers_both_directories(self):
        for folder in ("old", "new"):
            directory = self.repo / folder
            directory.mkdir()
            (directory / "AGENTS.md").write_text("Rules for " + folder)
        (self.repo / "old/code.py").write_text("VALUE = 1")
        command(self.repo, "add", ".")
        command(self.repo, "commit", "-qm", "rules")
        base = command(self.repo, "rev-parse", "HEAD").decode().strip()
        command(self.repo, "mv", "old/code.py", "new/code.py")
        command(self.repo, "commit", "-qm", "rename")
        command(self.repo, "config", "diff.renames", "true")
        sources = fv.required_sources(self.repo, {}, self.harness, base)
        for folder in ("old", "new"):
            self.assertIn(str(self.repo / folder / "AGENTS.md"), sources)

    def test_symlinked_cli_loads_helper(self):
        link = self.home / "wf-link"
        link.symlink_to(ROOT / "bin/wf")
        env = dict(os.environ, HARNESS_CONFIG=str(self.home / "missing"))
        result = subprocess.run([str(link), "final-verify", "--repo", str(self.repo), "--base", "HEAD", "--describe"],
                                env=env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["repo"], str(self.repo.resolve()))

    def test_tier_placement(self):
        for name, following in (("implement", "pr"), ("gated", "confirm")):
            workflow = json.loads((ROOT / "workflows" / (name + ".json")).read_text())
            for tier in ("T2", "T3"):
                phases = [p for p in workflow["phases"] if tier in p.get("tiers", [tier])]
                ids = [p["id"] for p in phases]
                self.assertEqual(ids.index("final_verify") + 1, ids.index(following))
                self.assertLess(ids.index("log"), ids.index("final_verify"))
            gate = next(p for p in workflow["phases"] if p["id"] == "final_verify")
            self.assertEqual(set(gate["tiers"]), {"T2", "T3"})
        fast = json.loads((ROOT / "workflows/implement-fast.json").read_text())
        self.assertNotIn("final_verify", [p["id"] for p in fast["phases"]])


def fixture(state_path):
    state_path = Path(state_path).resolve()
    state = json.loads(state_path.read_text())
    home = Path(tempfile.mkdtemp(prefix="final-fixture-", dir=state_path.parent))
    isolation = state.get("evidence", {}).get("isolate", {})
    if isolation.get("kind") == "worktree":
        repo = Path(isolation["path"])
    else:
        repo = home / "repo"
        init(repo)
    data = manifest(repo, {}, ROOT)
    source = home / "manifest.json"
    source.write_text(json.dumps(data))
    print(fv.run_checks(state, repo, source, home / "output", {}, ROOT))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--fixture":
        fixture(sys.argv[2])
    else:
        unittest.main()
