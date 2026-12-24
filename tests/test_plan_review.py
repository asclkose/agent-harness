#!/usr/bin/env python3
"""As of 2026-11-04: local plan-review receipt contract, not proof of UI/human provenance.

Run: python3 tests/test_plan_review.py
The --fixture helper writes explicitly synthetic manual receipts for run_tests.sh walkers;
all test state is isolated from real workflow runs. It is not an approval mechanism.
"""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / "bin/wf"
UTC = dt.timezone.utc


def iso(value):
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def receipt_for(state, state_path):
    stamp = iso(dt.datetime.now(UTC))
    return {
        "version": 1, "gate_id": str(uuid.uuid4()),
        "run_id": state.get("run_id") or state["started_at"],
        "workflow": state["workflow"], "state_path": str(Path(state_path).resolve()),
        "source": "manual", "decision": "approved",
        "risk": "high" if state.get("tier") == "T3" else "ordinary",
        "summary": "Exercise the isolated workflow test fixture.",
        "steps": ["Validate the receipt and advance the test run."],
        "risks": ["Synthetic fixture only; not approval for real work."],
        "estimate": "1-2 minutes", "presented_at": stamp, "resolved_at": stamp,
        "elapsed_ms": 0, "interacted": True, "displayed": True,
        "approval_quote": "I approve this isolated test fixture only.",
    }


class PlanReview(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.state_path = self.home / "state.json"
        self.receipt_path = self.home / "receipt.json"
        self.env = dict(os.environ, WF_HOME=str(self.home),
                        HARNESS_CONFIG=str(self.home / "no-config.json"),
                        WF_DEFS=str(ROOT / "workflows"), WF_TIERS=str(ROOT / "config/tiers.json"),
                        PYTHONDONTWRITEBYTECODE="1")
        for key in ("PI_SESSION_ID", "PI_SESSION_FILE", "CLAUDE_CODE_SESSION_ID"):
            self.env.pop(key, None)
        self.st = {
            "workflow": "implement", "run_id": str(uuid.uuid4()), "tier": "T2",
            "status": "active", "phase": "review_plan", "phase_index": 0,
            "phases": ["review_plan", "build"], "iterations": {}, "evidence": {},
            "started_at": iso(dt.datetime.now(UTC) - dt.timedelta(minutes=1)),
        }
        self.save_state()

    def save_state(self):
        self.state_path.write_text(json.dumps(self.st))

    def cli(self, *args, code=0):
        result = subprocess.run([str(WF), *args], env=self.env, cwd=self.home,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def receipt(self, **changes):
        data = receipt_for(self.st, self.state_path)
        data.update(changes)
        return data

    def timeout_receipt(self, **changes):
        resolved = dt.datetime.now(UTC) - dt.timedelta(seconds=1)
        data = self.receipt(source="pi_tui", decision="timeout_approved", interacted=False,
                            elapsed_ms=15000, presented_at=iso(resolved - dt.timedelta(seconds=15)),
                            resolved_at=iso(resolved))
        data.pop("approval_quote")
        data.update(changes)
        return data

    def pass_receipt(self, data, accepted=False):
        self.receipt_path.write_text(json.dumps(data))
        before = self.state_path.read_bytes()
        self.cli("pass", "--evidence", str(self.receipt_path), "--json", code=0 if accepted else 4)
        after = json.loads(self.state_path.read_text())
        if accepted:
            self.assertEqual(after["phase"], "build")
            evidence = after["evidence"]["review_plan"]
            for key in ("gate_id", "risk", "decision", "summary", "source"):
                self.assertEqual(evidence[key], data[key])
            self.assertEqual(evidence["kind"], "plan-review")
            self.assertEqual(evidence["path"], str(self.receipt_path))
            self.assertTrue(evidence["sha256"])
            return evidence
        self.assertEqual(self.state_path.read_bytes(), before, "refusal must not advance or alter state")

    def test_valid_pi_explicit_high_approval(self):
        data = self.receipt(source="pi_tui", risk="high", elapsed_ms=1000)
        data.pop("approval_quote")
        self.pass_receipt(data, accepted=True)

    def test_valid_pi_timeout_at_both_thresholds(self):
        self.pass_receipt(self.timeout_receipt(), accepted=True)

    def test_valid_manual_approval_preserves_exact_quote(self):
        data = self.receipt(approval_quote="Yes, implement exactly that plan.  No publishing.")
        evidence = self.pass_receipt(data, accepted=True)
        self.assertEqual(evidence["approval_quote"], data["approval_quote"])

    def test_manual_short_but_meaningful_yes_is_valid(self):
        self.pass_receipt(self.receipt(approval_quote="OK"), accepted=True)

    def test_manual_receipt_does_not_claim_a_pi_render(self):
        self.pass_receipt(self.receipt(displayed=False), accepted=True)

    def test_t3_explicit_approval_is_allowed(self):
        self.st["tier"] = "T3"
        self.save_state()
        self.pass_receipt(self.receipt(source="pi_tui", risk="high"), accepted=True)

    def test_old_run_uses_started_at_identity(self):
        self.st.pop("run_id")
        self.save_state()
        payload = json.loads(self.cli("next", "--json").stdout)
        self.assertEqual(payload["run_id"], self.st["started_at"])
        self.pass_receipt(self.receipt(), accepted=True)

    def test_old_receipt_cannot_authorize_new_run(self):
        self.pass_receipt(self.receipt(run_id=self.st["started_at"]))

    def test_wrong_run_workflow_and_state(self):
        for changes in ({"run_id": str(uuid.uuid4())}, {"workflow": "implement-fast"},
                        {"state_path": str(self.home / "another-state.json")}, {"state_path": "state.json"}):
            with self.subTest(changes=changes):
                self.pass_receipt(self.receipt(**changes))

    def test_realpath_state_identity(self):
        alias = self.home / "state-alias.json"
        alias.symlink_to(self.state_path)
        self.pass_receipt(self.receipt(state_path=str(alias)), accepted=True)

    def test_stale_reversed_future_and_malformed_timestamps(self):
        now = dt.datetime.now(UTC)
        cases = [
            {"presented_at": iso(now - dt.timedelta(minutes=2))},
            {"presented_at": iso(now), "resolved_at": iso(now - dt.timedelta(seconds=1))},
            {"resolved_at": iso(now + dt.timedelta(days=1))},
            {"presented_at": "2026-11-04"}, {"presented_at": "not a timestamp"},
            {"presented_at": "2026-11-04T12:00:00"}, {"resolved_at": 123},
            {"resolved_at": "2026-99-99T00:00:00Z"},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.pass_receipt(self.receipt(**changes))

    def test_iso_offset_timestamps_are_supported(self):
        stamp = (dt.datetime.now(UTC) - dt.timedelta(seconds=1)).astimezone(
            dt.timezone(dt.timedelta(hours=5, minutes=30))).isoformat()
        self.pass_receipt(self.receipt(presented_at=stamp, resolved_at=stamp), accepted=True)

    def test_feedback_cancel_wait_and_abort_do_not_approve(self):
        for decision in ("feedback", "cancelled", "wait", "abort", "approved ", "APPROVED"):
            with self.subTest(decision=decision):
                self.pass_receipt(self.receipt(decision=decision))

    def test_feedback_requires_new_review_before_advancing(self):
        feedback = self.receipt(decision="feedback")
        self.pass_receipt(feedback)
        fresh = self.receipt(summary="Revise the plan to incorporate the user's feedback.")
        self.assertNotEqual(feedback["gate_id"], fresh["gate_id"])
        self.pass_receipt(fresh, accepted=True)

    def test_timeout_rejects_high_manual_interacted_undisplayed_and_short_elapsed(self):
        for changes in ({"risk": "high"}, {"source": "manual"}, {"interacted": True},
                        {"displayed": False}, {"elapsed_ms": 14999}):
            with self.subTest(changes=changes):
                self.pass_receipt(self.timeout_receipt(**changes))

    def test_t3_ordinary_timeout_is_refused(self):
        self.st["tier"] = "T3"
        self.save_state()
        self.pass_receipt(self.timeout_receipt(risk="ordinary"))

    def test_fabricated_long_elapsed_with_short_timestamp_span_is_refused(self):
        data = self.timeout_receipt(elapsed_ms=15000)
        resolved = dt.datetime.fromisoformat(data["resolved_at"].replace("Z", "+00:00"))
        data["presented_at"] = iso(resolved - dt.timedelta(milliseconds=14999))
        self.pass_receipt(data)

    def test_pi_explicit_requires_display_and_interaction(self):
        for changes in ({"displayed": False}, {"interacted": False}):
            with self.subTest(changes=changes):
                self.pass_receipt(self.receipt(source="pi_tui", **changes))

    def test_manual_requires_meaningful_exact_quote(self):
        for value in (None, "", "  ", ".", "!!!", 123, ["yes"], "x" * 2001):
            with self.subTest(quote=value):
                self.pass_receipt(self.receipt(approval_quote=value))
        data = self.receipt()
        data.pop("approval_quote")
        self.pass_receipt(data)

    def test_all_required_fields_are_required(self):
        base = self.receipt()
        for key in set(base) - {"approval_quote"}:
            with self.subTest(missing=key):
                data = dict(base)
                data.pop(key)
                self.pass_receipt(data)

    def test_invalid_field_types_and_values(self):
        cases = {
            "version": [True, "1", 1.0, 2, None],
            "gate_id": ["", "   ", "not-a-uuid", 123, []],
            "run_id": [None, 123, [], ""], "workflow": [True, [], "implement "],
            "state_path": [True, [], "\x00bad", "x" * 4097],
            "source": [None, {}, "pi", " pi_tui"], "decision": [True, []],
            "risk": [None, {}, "low", "ordinary "],
            "summary": [None, [], "", "short", "........", "x" * 2001, "unsafe\x1b[2J"],
            "steps": [None, "a step", [], [""], [True], ["..."], ["test"] * 4, ["x" * 1001]],
            "risks": [None, "none", [], [" "], [{}], ["risk"] * 4],
            "estimate": [True, "", " ", ".", "x" * 121],
            "elapsed_ms": [True, "15000", -1, None, [], float("nan"), float("inf"), 10 ** 400],
            "displayed": [None, 1, "true"], "interacted": [None, 0, "false"],
        }
        for key, values in cases.items():
            for value in values:
                with self.subTest(field=key, value=value):
                    self.pass_receipt(self.receipt(**{key: value}))

    def test_receipt_requires_json_object(self):
        for value in ([], [self.receipt()], None, True, "approved", 1):
            with self.subTest(value=value):
                self.pass_receipt(value)

    def test_unreadable_invalid_oversized_and_nonfinite_json_refused(self):
        for blob in (b"", b"{bad json}", b"\xff", b" " * 65537,
                     json.dumps(self.receipt(extra=float("nan"))).encode(),
                     json.dumps(self.receipt(extra=float("inf"))).replace("Infinity", "1e999").encode()):
            with self.subTest(blob=blob[:40]):
                self.receipt_path.write_bytes(blob)
                self.cli("pass", "--evidence", str(self.receipt_path), code=4)
        self.cli("pass", "--evidence", str(self.home / "missing.json"), code=4)
        self.cli("pass", "--evidence", str(self.home), code=4)
        self.cli("pass", "--evidence", "The human approved the plan", code=4)
        self.cli("pass", code=4)

    def test_next_json_has_identity_status_tier_and_receipt_hint(self):
        payload = json.loads(self.cli("next", "--json").stdout)
        for key in ("run_id", "workflow", "tier", "status"):
            self.assertEqual(payload[key], self.st[key])
        self.assertEqual(payload["state_path"], str(self.state_path.resolve()))
        self.assertIn("wf pass --evidence <receipt.json>", payload["commands"])
        self.assertEqual(payload["evidence"], "plan-review")
        for status, code in (("escalated", 1), ("done", 0)):
            self.st.update(status=status, phase=None if status == "done" else "review_plan")
            self.save_state()
            payload = json.loads(self.cli("next", "--json", code=code).stdout)
            self.assertEqual(payload["run_id"], self.st["run_id"])
            self.assertEqual(payload["status"], status)
            self.assertEqual(payload["state_path"], str(self.state_path.resolve()))

    def test_new_starts_get_distinct_uuid_identity_even_same_second(self):
        first = json.loads(self.cli("start", "implement-fast", "--force", "--json").stdout)
        second = json.loads(self.cli("start", "implement-fast", "--force", "--json").stdout)
        self.assertEqual(str(uuid.UUID(first["run_id"])), first["run_id"])
        self.assertNotEqual(first["run_id"], second["run_id"])

    def test_explicit_override_remains_auditable(self):
        self.cli("pass", "--override", "meh", code=4)
        reason = "Human explicitly accepted this plan without a receipt."
        self.cli("pass", "--override", reason)
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["phase"], "build")
        self.assertEqual(state["overrides"][0]["reason"], reason)
        self.assertEqual(state["evidence"]["review_plan"]["kind"], "override")

    def test_workflow_gate_immediately_precedes_implementation_at_every_tier(self):
        for workflow, implementation in (("implement", "build"), ("implement-fast", "build"), ("gated", "handoff")):
            definition = json.loads((ROOT / "workflows" / (workflow + ".json")).read_text())
            for tier in definition["tiers"]:
                with self.subTest(workflow=workflow, tier=tier):
                    state = json.loads(self.cli("start", workflow, "--tier", tier, "--force", "--json").stdout)
                    phases = state["phases"]
                    self.assertEqual(phases[phases.index(implementation) - 1], "review_plan")
                    gate = next(p for p in definition["phases"] if p["id"] == "review_plan")
                    self.assertTrue(gate["gate"])
                    self.assertEqual(gate["evidence"], "plan-review")
                    for instruction in ("implementation_gate", "ALONE", "1-3 steps", "1-3 risks", "T3",
                                        "uncertainty is high", "15-second", "fresh review", "explicit approval",
                                        "exact user approval quote", "never use sleep", "deletion approvals are unchanged"):
                        self.assertIn(instruction, gate["do"])

    def test_frozen_old_run_phase_list_is_preserved(self):
        self.st.pop("run_id")
        self.st.update(phases=["recall", "build"], phase="recall")
        self.save_state()
        self.cli("pass")
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state["phase"], "build")
        self.assertEqual(state["phases"], ["recall", "build"])


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--fixture":
        state_path, output = map(Path, sys.argv[2:])
        output.write_text(json.dumps(receipt_for(json.loads(state_path.read_text()), state_path)))
        print(output)
    else:
        unittest.main()
