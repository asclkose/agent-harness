#!/usr/bin/env python3
"""As of 2026-11-03: regression checks for reusable workflow instruction wiring.
These verify instructions are reachable, not that an agent obeys them.
Run: python3 tests/test_change_checks.py
"""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs/CHANGE-CHECKS.md"
REFERENCE = "{bin}/../docs/CHANGE-CHECKS.md"
WIRES = {
    ("implement", "build"): "Contract-first implementation and review",
    ("implement-fast", "build"): "Contract-first implementation and review",
    ("pr-review", "checklist"): "Contract-first implementation and review",
    ("spec", "architect"): "Proportionate planning",
    ("project-plan", "approach"): "Proportionate planning",
    ("eval-tool", "audit"): "Skill invocation and trust",
}


class ChangeChecks(unittest.TestCase):
    def test_phase_references_resolve_to_real_sections(self):
        guide = GUIDE.read_text()
        for (name, phase_id), section in WIRES.items():
            with self.subTest(workflow=name, phase=phase_id):
                workflow = json.loads((ROOT / f"workflows/{name}.json").read_text())
                prompt = next(p["do"] for p in workflow["phases"] if p["id"] == phase_id)
                self.assertIn(REFERENCE, prompt)
                self.assertIn(section, prompt)
                self.assertIn(f"## {section}\n", guide)

    def test_actual_cli_json_exposes_phase_instructions(self):
        # Plain `show` intentionally lists phase names, not instructions.
        # `next` resolves {bin}; JSON `show` exposes the stored definition.
        for (name, phase_id), section in WIRES.items():
            with self.subTest(workflow=name):
                result = subprocess.run(
                    [str(ROOT / "bin/wf"), "show", name, "--json"],
                    check=True, capture_output=True, text=True,
                )
                phase = next(p for p in json.loads(result.stdout)["phases"] if p["id"] == phase_id)
                self.assertIn(REFERENCE, phase["do"])
                self.assertIn(section, phase["do"])

    def test_direct_review_skill_reaches_same_guide(self):
        skill = ROOT / "claude/skills/review-pipeline/SKILL.md"
        relative = "../../../docs/CHANGE-CHECKS.md"
        self.assertIn(relative + "#contract-first-implementation-and-review", skill.read_text())
        self.assertEqual((skill.parent / relative).resolve(), GUIDE)
        self.assertIn("not permission for a third review pass", skill.read_text())

    def test_guidance_keeps_scope_and_permissions_explicit(self):
        guide = GUIDE.read_text()
        for constraint in (
            "Keep trust-boundary input validation",
            "Do not\ninstall a second framework",
            "More\nrows in the table do not authorize more implementation scope",
            "A smoke pass\nis **not adoption evidence**",
            "approval gates",
        ):
            with self.subTest(constraint=constraint):
                self.assertIn(constraint, guide)


if __name__ == "__main__":
    unittest.main()
