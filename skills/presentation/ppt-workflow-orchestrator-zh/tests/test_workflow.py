import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "ppt_workflow.py"
VALIDATE = ROOT / "scripts" / "validate_contract.py"
DELIVERY = ROOT / "scripts" / "validate_delivery.py"


class WorkflowTests(unittest.TestCase):
    def run_cli(self, *args, ok=True):
        cp = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *map(str, args)], text=True, capture_output=True, encoding="utf-8")
        if ok and cp.returncode:
            self.fail(cp.stdout + cp.stderr)
        return cp

    def write(self, project, rel, value):
        path = project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")
        return path

    def test_vertical_slice_requires_approved_checks_and_risk_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            self.write(project, "workflow-state.json", {"current_stage": "vertical-slice", "history": []})
            self.write(project, "slide-spec.json", {"slides": [
                {"slide_id": "S01", "risk_families": []},
                {"slide_id": "S02", "risk_families": ["loop"]},
                {"slide_id": "S03", "risk_families": []},
                {"slide_id": "S04", "risk_families": ["dense-table"]},
            ]})
            slice_path = project / "slice/presentation-slice.pptx"
            slice_path.parent.mkdir()
            ns = "http://schemas.openxmlformats.org/presentationml/2006/main"
            with ZipFile(slice_path, "w") as zip_file:
                parts = "".join(f'<p:sldId id="{n}" />' for n in range(256, 260))
                zip_file.writestr("ppt/presentation.xml", f'<p:presentation xmlns:p="{ns}"><p:sldIdLst>{parts}</p:sldIdLst></p:presentation>')
            self.write(project, "slice/montage.png", b"png")
            review = {
                "reviewer": "QA",
                "approved": True,
                "pptx_sha256": hashlib.sha256(slice_path.read_bytes()).hexdigest(),
                "checks": {},
                "sampled_slide_ids": ["S01", "S02", "S03", "S04"],
                "risk_family_slides": {"loop": "S02", "dense-table": "S04"},
            }

            def advance():
                self.write(project, "slice/manual-review.json", review)
                return self.run_cli("advance", "--project", project, "--to", "full-build", ok=False)

            self.assertNotEqual(advance().returncode, 0)
            review["checks"] = dict.fromkeys(
                ("theme_fit", "typography", "visual_motif", "information_density", "chart_readability", "template_feel"), True
            )
            for key, invalid in (
                ("approved", "true"),
                ("risk_family_slides", {"loop": "S02"}),
                ("risk_family_slides", {"loop": "S01", "dense-table": "S04"}),
                ("sampled_slide_ids", ["S01", "S02", "S03"]),
                ("sampled_slide_ids", ["S01", "S02", "S03", "S99"]),
                ("pptx_sha256", "stale"),
            ):
                with self.subTest(key=key, invalid=invalid):
                    original = review[key]
                    review[key] = invalid
                    blocked = advance()
                    self.assertNotEqual(blocked.returncode, 0)
                    self.assertIn("vertical-slice", blocked.stderr)
                    review[key] = original
            self.assertEqual(advance().returncode, 0)

    def test_all_four_primary_modes_initialize(self):
        with tempfile.TemporaryDirectory() as td:
            for mode in ("planning-only","from-scratch","from-template","edit-existing"):
                project=Path(td)/mode; self.run_cli("init","--project",project,"--mode",mode)
                state=json.loads((project/"workflow-state.json").read_text(encoding="utf-8")); self.assertEqual(state["mode"],mode)

    def test_contract_rejects_unknown_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            spec = {"deck": {"title": "x", "target_slides": 1}, "slides": [{
                "slide_id":"S01","section":"x","purpose":"x","audience_takeaway":"x","claim":"x",
                "evidence_refs":["SRC-404"],"visual_type":"hero","layout_family":"hero","dominant_asset":None,
                "content_blocks":[],"text_budget":{"title":18,"body":20,"footer":10},"source_footer":["SRC-404"],
                "speaker_notes":"x","qa_checks":["x"]}]}
            sources = {"sources": [{"source_id": "SRC-001", "title": "known"}]}
            (td/"spec.json").write_text(json.dumps(spec), encoding="utf-8")
            (td/"sources.json").write_text(json.dumps(sources), encoding="utf-8")
            cp = subprocess.run([sys.executable, str(VALIDATE), "--spec", str(td/"spec.json"), "--sources", str(td/"sources.json")], text=True, capture_output=True, encoding="utf-8")
            self.assertNotEqual(cp.returncode, 0)
            self.assertIn("SRC-404", cp.stdout)

    def test_contract_accepts_markdown_source_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            td=Path(td); spec={"deck":{"target_slides":1},"slides":[{"slide_id":"S01","section":"x","purpose":"x","audience_takeaway":"x","claim":"x","evidence_refs":["SRC-001"],"visual_type":"hero","layout_family":"hero","dominant_asset":None,"content_blocks":[],"text_budget":{"title":5,"body":5,"footer":10},"source_footer":["SRC-001"],"speaker_notes":"x","qa_checks":["x"]}]}
            (td/"spec.json").write_text(json.dumps(spec),encoding="utf-8"); (td/"sources.md").write_text("| ID | 来源 |\n|---|---|\n| SRC-001 | 本地计划 |\n",encoding="utf-8")
            cp=subprocess.run([sys.executable,str(VALIDATE),"--spec",str(td/"spec.json"),"--sources",str(td/"sources.md")],text=True,capture_output=True)
            self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)

    def prepare_ship(self, project, stage):
        self.write(project, "workflow-state.json", {"current_stage": stage, "history": []})
        self.write(project, "qa/pass2/montage.png", b"png")
        deck = self.write(project, "presentation.pptx", b"current PPTX fixture")
        return hashlib.sha256(deck.read_bytes()).hexdigest()

    def report(self, status, sha):
        return f"# PPT QA 报告\n\n- 结论：**{status}**\n- PPTX SHA-256: `{sha}`\n"

    def test_ship_rejects_quoted_pass_and_stale_hash(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            sha = self.prepare_ship(project, "fix-loop")
            for report in (
                "# Narrative\n\n- 结论：**PASS**",
                self.report("CAUTION", sha) + "- 例：结论：**PASS**",
                self.report("PASS", "a" * 64),
                b"\xff",
            ):
                with self.subTest(report=report):
                    self.write(project, "qa/pass2/qa-report.md", report)
                    cp = self.run_cli("advance", "--project", project, "--to", "ship", ok=False)
                    self.assertNotEqual(cp.returncode, 0)
            self.write(project, "qa/pass2/qa-report.md", self.report("PASS", sha))
            self.run_cli("advance", "--project", project, "--to", "ship")
            self.write(project, "presentation.pptx", b"changed fixture")
            audited = self.run_cli("audit", "--project", project, ok=False)
            self.assertNotEqual(audited.returncode, 0)
            self.assertEqual(json.loads(audited.stdout)["current_stage"], "fix-loop")

    def test_delivery_blocks_unreadable_evidence_and_accepts_current_review(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            sha = self.prepare_ship(project, "ship")
            for rel in (
                "presentation.pdf", "brief.md", "sources.md", "claim-evidence-map.md", "storyline.md",
                "slide-spec.json", "PRESENTATION_DESIGN.md", "qa-report.md", "qa/pass1/qa-report.md", "qa/fix-log.md",
                "speaker-timing.json", "assets/a", "data/a", "src/a",
            ):
                self.write(project, rel, "fixture")

            def validate():
                return subprocess.run(
                    [sys.executable, "-X", "utf8", str(DELIVERY), str(project), "--output", str(project / "manifest.json")],
                    text=True, capture_output=True, encoding="utf-8",
                )

            self.write(project, "qa/pass2/qa-report.md", self.report("PASS", sha))
            success = validate()
            self.assertEqual(success.returncode, 0, success.stdout + success.stderr)
            self.write(project, "workflow-state.json", b"{malformed")
            self.write(project, "qa/pass2/qa-report.md", b"\xff")
            blocked = validate()
            self.assertNotEqual(blocked.returncode, 0, blocked.stdout)
            report = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "BLOCK")
            self.assertEqual({i["path"] for i in report["issues"]}, {"workflow-state.json", "qa/pass2/qa-report.md"})

    def test_delivery_rejects_non_self_contained_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            cp=subprocess.run([sys.executable,str(DELIVERY),td,"--output",str(Path(td)/"manifest.json")],text=True,capture_output=True)
            self.assertNotEqual(cp.returncode,0); self.assertIn("missing required file",cp.stdout)


if __name__ == "__main__":
    unittest.main()
