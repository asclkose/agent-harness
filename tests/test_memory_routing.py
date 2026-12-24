#!/usr/bin/env python3
"""Exercise project-scoped memory and startup without a global installation."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]


class MemoryRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.vault = Path(self.tmp.name) / 'vault'
        self.harness = self.vault / 'agent-harness'
        self.work = self.vault / 'workcontext'
        self.work.mkdir(parents=True)
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(('ACTIVITY_', 'GIT_'))}
        self.env['PATH'] = '/usr/bin:/bin'
        for relative in ('bin/activity', 'claude/hooks/activity-catchup.sh',
                         'claude/hooks/activity-unlogged.sh'):
            dest = self.harness / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SOURCE / relative, dest)
        self.cli = self.harness / 'bin/activity'
        self.hook = self.harness / 'claude/hooks/activity-catchup.sh'
        self.run_cmd(['git', 'init', '-q'], self.work)

    def run_cmd(self, args, cwd, **env):
        return subprocess.run([str(a) for a in args], cwd=cwd,
                              env={**self.env, **env}, text=True,
                              capture_output=True, check=True).stdout

    def log(self, cwd, summary, **env):
        return self.run_cmd([self.cli, 'log', '--kind', 'note', '--scope', 'test',
                             '--summary', summary, '--why', 'routing test'], cwd, **env)

    def test_nested_work_write_and_catchup_stay_in_work_repo(self):
        nested = self.work / 'Work/project'
        nested.mkdir(parents=True)
        self.log(nested, 'WORK_ONLY_SENTINEL')
        self.assertTrue((self.work / 'activity/log.jsonl').is_file())
        self.assertFalse((self.harness / 'activity/log.jsonl').exists())
        out = self.run_cmd(['bash', self.hook], nested)
        self.assertIn('WORK_ONLY_SENTINEL', out)

    def test_vault_startup_without_cli_on_path(self):
        self.log(self.vault, 'HARNESS_SENTINEL')
        out = self.run_cmd(['bash', self.hook], self.vault)
        self.assertIn('HARNESS_SENTINEL', out)

    def test_symlinked_hook_uses_real_installation_and_correct_store(self):
        self.log(self.work, 'WORK_ONLY_SENTINEL')
        self.log(self.vault, 'HARNESS_ONLY_SENTINEL')
        link = Path(self.tmp.name) / 'catchup'
        link.symlink_to(self.hook)
        out = self.run_cmd(['bash', link], self.work)
        self.assertIn('WORK_ONLY_SENTINEL', out)
        self.assertNotIn('HARNESS_ONLY_SENTINEL', out)

    def test_explicit_root_overrides_cwd(self):
        self.log(self.vault, 'EXPLICIT_WORK', ACTIVITY_ROOT=str(self.work))
        rows = [json.loads(l) for l in (self.work / 'activity/log.jsonl').read_text().splitlines()]
        self.assertEqual(rows[0]['summary'], 'EXPLICIT_WORK')
        self.assertFalse((self.harness / 'activity/log.jsonl').exists())

    def test_shared_preferences_stored_in_harness_and_reach_empty_work_repo(self):
        self.run_cmd([self.cli, 'pref', 'GENERAL_STYLE_SENTINEL'], self.vault)
        self.assertTrue((self.harness / 'activity/global/PREFERENCES.md').is_file())
        out = self.run_cmd(['bash', self.hook], self.work)
        self.assertIn('GENERAL_STYLE_SENTINEL', out)
        self.assertFalse((self.work / 'activity').exists())

    def test_unrelated_directory_does_not_receive_harness_history(self):
        self.log(self.vault, 'HARNESS_ONLY_SENTINEL')
        out = self.run_cmd(['bash', self.hook], Path(self.tmp.name))
        self.assertEqual(out, '')


if __name__ == '__main__':
    unittest.main()
