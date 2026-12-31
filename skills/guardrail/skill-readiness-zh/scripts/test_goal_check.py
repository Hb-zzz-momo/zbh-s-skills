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

    def staged(self):
        self.route = self.root / "route.json"
        self.sample = self.root / "sample.json"
        self.goal["start"] = {
            "before": [{"id": "output", "file": self.route.name,
                        "json_fields": {"external": False, "queries": []}}],
            "sample": [{"id": "output", "file": self.sample.name, "json_equal": {"share": 0.75}}],
        }
        self.freeze(json_equal={"share": 0.60})
        self.route.write_text('{"external":false,"queries":[],"source":"local"}')
        self.sample = self.root / self.run_stage("before")["before_sha256"] / self.sample.name
        self.sample.parent.mkdir()
        self.sample.write_text('{"share":0.75}')

    def run_stage(self, stage, before=None):
        from goal_check import checkpoint
        return checkpoint(self.plan, self.digest, stage, before=before)

    def test_saved_intake_keeps_scope_on_correction_and_explicit_repin(self):
        self.freeze(exact_text="one")
        self.record("one")
        self.check()
        saved = self.digest
        receipt = self.root / "intake.json"
        receipt.write_text(json.dumps({"goals": saved, "scope": ["output"]}))
        self.assertEqual(verify(self.root, None, self.proof)["checked"], ["output"])
        self.req["exact_text"] = "two"
        self.plan.write_text(json.dumps(self.goal), encoding="utf8")
        self.digest = sha256(self.plan.read_bytes()).hexdigest()
        self.record("two")
        with self.assertRaisesRegex(ValueError, "conflicting goals"):
            self.check()
        with self.assertRaisesRegex(ValueError, "goals changed"):
            load_plan(self.plan)
        self.freeze(exact_text="one")
        self.record("one")
        self.assertEqual(self.check()["status"], "EVIDENCE_MATCHED")
        receipt.write_text(json.dumps({"goals_sha256": saved, "scope": ["output", "missing"]}))
        with self.assertRaisesRegex(ValueError, "missing"):
            self.check()

    def test_scope_is_local_and_malformed_intake_cannot_fall_back(self):
        self.freeze()
        receipt = self.root / "intake.json"
        child = self.root / "other"
        child.mkdir()
        (child / "goals.json").write_bytes(self.plan.read_bytes())
        for invalid in ['{}', 'null', '{"goals":1,"goals":2}',
                        json.dumps({"goals": self.digest, "scope": []}),
                        json.dumps({"goals": self.digest, "scope": ["output", "output"]}),
                        json.dumps({"status": "BLOCK", "goals": self.digest})]:
            receipt.write_text(invalid)
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                load_plan(self.plan, self.digest)
            self.assertEqual(load_plan(child)[1], self.digest)

    def test_receipt_is_not_a_preview_or_deliverable_but_separate_output_is_valid(self):
        from goal_check import checkpoint
        self.req["file"] = "intake.json"
        self.freeze(contains=["output"])
        self.artifact = self.root / "intake.json"
        self.record(json.dumps({"goals": self.digest, "scope": ["output"]}))
        with self.assertRaisesRegex(ValueError, "circular evidence"):
            self.check()
        folder = self.root / "generated"
        folder.mkdir()
        self.artifact = folder / "intake.json"
        self.record("output belongs to the other directory")
        self.proof.write_text(json.dumps(self.report))
        self.assertEqual(verify(self.plan, None, self.proof, folder)["content_checks"], ["output"])
        self.req["file"] = "file.txt"
        self.goal["start"] = {
            "before": [{"id": "output", "file": "intake.json", "json_fields": {"scope": ["output"]}}],
            "sample": [{"id": "output", "file": "trial", "exact_text": "first row"}]}
        self.plan.write_text(json.dumps(self.goal))
        (self.root / "intake.json").write_text(json.dumps(
            {"goals": sha256(self.plan.read_bytes()).hexdigest(), "scope": ["output"]}))
        with self.assertRaisesRegex(ValueError, "reused evidence path"):
            checkpoint(self.plan, None, "before")

    def test_inherited_pin_preserves_preflight_and_sample_checks(self):
        from goal_check import checkpoint
        self.staged()
        (self.root / "intake.json").write_text(json.dumps(
            {"status": "PLANNED", "goals_sha256": self.digest, "scope": ["output"]}))
        before = checkpoint(self.root, None, "before")["before_sha256"]
        self.assertEqual(checkpoint(self.root, None, "sample", before=before)["status"],
                         "SAMPLE_MATCHED")
        self.route.write_text('{"external":true,"queries":[]}')
        with self.assertRaises(ValueError):
            checkpoint(self.root, None, "sample", before=before)

    def test_wrong_route_stops_before_any_sample_or_batch(self):
        self.staged()
        self.sample.unlink()
        for actual in ['{"external":true,"queries":[]}', '{"external":0,"queries":[]}',
                       '{"external":false,"queries":["remote"]}', '{"external":false}',
                       '{"external":true,"external":false,"queries":[]}']:
            self.route.write_text(actual)
            with self.subTest(actual=actual), self.assertRaises(ValueError):
                self.run_stage("before")
        self.route.write_text('{"external":false,"queries":[]}')
        before = self.run_stage("before")["before_sha256"]
        with self.assertRaisesRegex(ValueError, "sample"):
            self.run_stage("sample", before)

    def test_sample_cannot_be_skipped_and_does_not_certify_delivery(self):
        self.staged()
        self.record('{"share":0.60}')
        with self.assertRaisesRegex(ValueError, "sample_sha256"):
            self.check()
        with self.assertRaisesRegex(ValueError, "before"):
            self.run_stage("sample")
        initial = self.run_stage("before")
        self.assertEqual(initial["status"], "BEFORE_MATCHED")
        self.sample.write_text('{"share":1.0}')
        with self.assertRaisesRegex(ValueError, "JSON mismatch"):
            self.run_stage("sample", initial["before_sha256"])
        self.sample.write_text('{"share":0.75}')
        tested = self.run_stage("sample", initial["before_sha256"])
        self.assertEqual(tested["status"], "SAMPLE_MATCHED")
        self.record('{"share":0.75}')
        self.report["sample_sha256"] = tested["sample_sha256"]
        with self.assertRaisesRegex(ValueError, "JSON mismatch"):
            self.check()
        self.record('{"share":0.60}')
        self.report["sample_sha256"] = tested["sample_sha256"]
        self.assertEqual(self.check()["status"], "EVIDENCE_MATCHED")
        self.sample.write_text('{"share":1.0}')
        with self.assertRaises(ValueError):
            self.check()

    def test_changed_execution_path_requires_a_new_sample(self):
        self.staged()
        first = self.run_stage("before")["before_sha256"]
        passed = self.run_stage("sample", first)
        self.route.write_text('{"external":false,"queries":[],"source":"other"}')
        with self.assertRaisesRegex(ValueError, "before"):
            self.run_stage("sample", first)
        second = self.run_stage("before")["before_sha256"]
        with self.assertRaisesRegex(ValueError, "sample"):
            self.run_stage("sample", second)
        new_sample = self.root / second / self.sample.name
        new_sample.parent.mkdir()
        new_sample.write_text('{"share":0.75}')
        self.assertEqual(self.run_stage("sample", second)["status"], "SAMPLE_MATCHED")
        self.record('{"share":0.60}')
        self.report["sample_sha256"] = passed["sample_sha256"]
        with self.assertRaisesRegex(ValueError, "sample"):
            self.check()

    def test_status_alone_is_not_an_observation(self):
        self.staged()
        for check in [{"exact_text": "PASS"}, {"json_equal": "通过"}, {"json_fields": {"status": "PASS"}},
                      {"json_equal": {"ok": True}}, {"json_equal": None}]:
            self.goal["start"]["sample"] = [dict(id="output", file="trial", **check)]
            with self.subTest(check=check), self.assertRaises(ValueError):
                self.freeze()

    def test_legacy_plan_has_no_implicit_early_result(self):
        self.freeze()
        with self.assertRaises(ValueError):
            self.run_stage("before")

    def test_early_proof_needs_a_real_check_and_a_distinct_path(self):
        self.staged()
        item = self.goal["start"]["sample"][0]
        for row in [{"id": "output", "file": "sample.json"},
                    dict(item, file="../other"), dict(item, file=self.route.name),
                    dict(item, file="result"), dict(item, id="unrelated"),
                    dict(item, json_fields={})]:
            self.goal["start"]["sample"] = [row]
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.freeze()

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
