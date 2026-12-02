import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_qa_report.py"
SOURCE_HASH = "a" * 64


class QaGateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.render = {"backend": "test", "slide_count": 3, "source_sha256": SOURCE_HASH}
        self.review = json.loads((ROOT / "assets/manual-review-template.json").read_text(encoding="utf-8"))
        self.review.update(reviewer="QA", approved=True, pptx_sha256=SOURCE_HASH)
        self.review["checks"] = dict.fromkeys(self.review["checks"], True)

    def write_json(self, name, data):
        path = self.root / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def run_qa(self, use_review=True):
        report = self.root / "qa.md"
        cmd = [sys.executable, "-X", "utf8", str(SCRIPT), "--output", str(report), "--fix-log", str(self.root / "fix.md")]
        for name, data in {"render": self.render, "text": {}, "geometry": {}, "images": {}}.items():
            cmd += [f"--{name}", self.write_json(name, data)]
        if use_review:
            cmd += ["--manual-review", self.write_json("manual", self.review)]
        cp = subprocess.run(cmd, text=True, capture_output=True, encoding="utf-8")
        self.assertTrue(report.is_file(), cp.stdout + cp.stderr)
        return cp.returncode, report.read_text(encoding="utf-8")

    def test_missing_manual_review_cannot_pass(self):
        code, report = self.run_qa(use_review=False)
        self.assertNotEqual(code, 0)
        self.assertIn("**CAUTION**", report)

    def test_completed_manual_review_allows_pass(self):
        code, report = self.run_qa()
        self.assertEqual(code, 0, report)
        self.assertIn("**PASS**", report)

    def test_applicable_risk_failure_blocks(self):
        for check in ("connector_semantics", "text_container_fit", "risk_family_coverage"):
            with self.subTest(check=check):
                self.review["checks"][check] = False
                code, report = self.run_qa()
                self.assertNotEqual(code, 0)
                self.assertIn("**BLOCK**", report)
                self.review["checks"][check] = True

    def test_missing_and_non_boolean_checks_cannot_pass(self):
        del self.review["checks"]["connector_semantics"]
        self.assertNotEqual(self.run_qa()[0], 0)
        self.review["checks"]["connector_semantics"] = "true"
        self.assertNotEqual(self.run_qa()[0], 0)

    def test_unapproved_or_stale_review_cannot_pass(self):
        for key, invalid in (("approved", False), ("approved", "true"), ("pptx_sha256", "b" * 64)):
            with self.subTest(key=key, invalid=invalid):
                original = self.review[key]
                self.review[key] = invalid
                self.assertNotEqual(self.run_qa()[0], 0)
                self.review[key] = original

    def test_legacy_render_without_hash_cannot_pass(self):
        del self.render["source_sha256"]
        self.assertNotEqual(self.run_qa()[0], 0)


if __name__ == "__main__":
    unittest.main()
