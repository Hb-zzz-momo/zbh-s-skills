"""Paired tests for result checks. No network, credentials or user artifacts."""
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest

from goal_check import load_plan, verify


class GoalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.plan = self.root / "goals.json"
        self.proof = self.root / "proof.json"
        self.artifact = self.root / "result"
        self.req = {"id": "output", "source": "user message 1", "criterion": "Compare with known output",
                    "file": "result"}
        self.goal = {"goal": "Return the requested result", "assumption": "One example covers all inputs",
                     "probe": "Vary one input while keeping the method", "requirements": [self.req]}

    def freeze(self, **kwargs):
        self.req.update(kwargs)
        self.plan.write_text(json.dumps(self.goal), encoding="utf-8")
        self.digest = load_plan(self.plan)[1]

    def record(self, value):
        raw = value.encode()
        self.artifact.write_bytes(raw)
        self.row = {"id": "output", "location": "result, line 1", "status": "PASS",
                    "observed": "Compared file with reference", "sha256": sha256(raw).hexdigest()}
        self.report = {"goals_sha256": self.digest, "probe_result": "Compared positive and negative cases",
                       "results": [self.row]}

    def check(self):
        self.proof.write_text(json.dumps(self.report), encoding="utf-8")
        return verify(self.plan, self.digest, self.proof)

    def test_code_behavior_including_boundary(self):
        self.freeze(json_equal=[0, 1, 1])
        for impl, expected in [(lambda x: x > 0, False), (lambda x: x >= 0, True)]:
            self.record(json.dumps([int(impl(x)) for x in (-1, 0, 1)]))
            if not expected:
                with self.assertRaisesRegex(ValueError, "JSON mismatch"):
                    self.check()
            else:
                self.assertEqual(self.check()["content_checks"], ["output"])

    def test_data_includes_pending(self):
        self.freeze(json_equal={"share": 0.75})
        for denominator in [3, 4]:
            self.record(json.dumps({"share": 3 / denominator}))
            if denominator == 3:
                with self.assertRaisesRegex(ValueError, "JSON mismatch"):
                    self.check()
            else:
                self.assertEqual(self.check()["status"], "EVIDENCE_MATCHED")

    def test_json_type_is_significant(self):
        self.freeze(json_equal={"count": 1})
        self.record('{"count":true}')
        with self.assertRaisesRegex(ValueError, "JSON mismatch"):
            self.check()
        self.record('{"count":1}')
        self.check()

    def test_strict_output_suppresses_explanation(self):
        self.freeze(exact_text="2 GiB")
        for value in ["Answer: 2 GiB", "2 GiB\n", "2 GiB\nReferences"]:
            self.record(value)
            with self.assertRaisesRegex(ValueError, "exact text mismatch"):
                self.check()
        self.record("2 GiB")
        self.check()

    def test_handoff_cannot_redefine_output(self):
        self.freeze(contains=["responsibilities", "verified invoices"])
        self.record("responsibilities")
        with self.assertRaisesRegex(ValueError, "required text missing"):
            self.check()
        self.record("responsibilities: verified invoices")
        self.check()
        self.req["contains"].pop()
        self.plan.write_text(json.dumps(self.goal), encoding="utf-8")
        self.report["goals_sha256"] = load_plan(self.plan)[1]
        with self.assertRaisesRegex(ValueError, "goals changed"):
            self.check()

    def test_changed_artifact_needs_new_evidence(self):
        self.freeze()
        self.record("v1")
        self.assertEqual(self.check()["record_only"], ["output"])
        self.artifact.write_bytes(b"v2")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            self.check()
        self.record("v2")
        self.check()

    def test_incomplete_or_wrong_scope_never_matches(self):
        self.freeze()
        self.record("current")
        self.check()
        for results in [[], [self.row, self.row], [dict(self.row, id="other")], [dict(self.row, status="PENDING")],
                        [dict(self.row, observed="PASS")], [dict(self.row, location=" ")]]:
            with self.subTest(rows=results), self.assertRaises(ValueError):
                self.report.update(results=results)
                self.check()
        self.report.update(results=[self.row], probe_result="TBD")
        with self.assertRaisesRegex(ValueError, "probe_result"):
            self.check()

    def test_independent_scope_detects_an_initial_omission(self):
        self.freeze(exact_text="created")
        self.record("created")
        self.check()
        with self.assertRaisesRegex(ValueError, "omitted from original plan"):
            verify(self.plan, self.digest, self.proof, required_ids=["output", "refund"])
        result = verify(self.plan, self.digest, self.proof, required_ids=["output"])
        self.assertEqual(result["independent_ids_checked"], ["output"])

    def test_nonempty_structured_location_and_explicit_empty_text(self):
        self.freeze()
        self.record("")
        with self.assertRaisesRegex(ValueError, "empty artifact"):
            self.check()
        self.freeze(exact_text="")
        self.record("")
        self.row["location"] = "OK"
        self.check()
        self.record(" ")
        with self.assertRaisesRegex(ValueError, "exact text"):
            self.check()

    def test_untrusted_input_cannot_skip_checks(self):
        for bad in ({"file": "../other"}, {"file": "D:/other"}, {"file": "/other"}, {"file": r"folder\file"},
                    {"criterion": ""}, {"source": "tbd"}, {"contain": ["thing"]}, {"contains": [""]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.plan.write_text(json.dumps(dict(self.goal, requirements=[dict(self.req, **bad)])), encoding="utf-8")
                load_plan(self.plan)
        self.plan.write_bytes(b'{"goal":"a","goal":"b"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            load_plan(self.plan)


if __name__ == "__main__":
    unittest.main()
