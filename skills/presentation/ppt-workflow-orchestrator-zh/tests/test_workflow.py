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

    def goal_fixture(self, project, stage, slides=None):
        plan = {"goal": "Explain the design", "assumption": "The title may suffice",
                "probe": "Remove the explanation and keep the title",
                "requirements": [{"id": "design", "source": "brief 1", "criterion": "Explain the roles",
                                  "file": "presentation.pptx", "contains": ["checked records"]}]}
        goals = self.write(project, "goals.json", plan)
        digest = hashlib.sha256(goals.read_bytes()).hexdigest()
        self.write(project, "workflow-state.json", {"current_stage": stage, "history": [], "goals_sha256": digest})
        if slides is None:
            slides = [{"slide_id": "S01", "risk_families": []}]
        for slide in slides:
            slide.update(section="team", purpose="design", audience_takeaway="team roles",
                         claim="One person checked records", evidence_refs=["SRC-001"],
                         visual_type="text", layout_family="plain", dominant_asset=None, content_blocks=[],
                         text_budget={"title": 45, "body": 50, "footer": 10}, source_footer=["SRC-001"],
                         speaker_notes="roles", qa_checks=["readable"])
        slides[0]["goal_ids"] = ["design"]
        self.write(project, "slide-spec.json", {"deck": {"target_slides": len(slides)}, "slides": slides})
        return digest

    def test_goals_must_survive_intake_and_handoff(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            self.run_cli("init", "--project", project, "--mode", "from-scratch")
            for name in ("brief", "material-inventory", "missing-information", "sources", "claim-evidence-map"):
                self.write(project, name + ".md", "source")
            args = ("advance", "--project", project, "--to")
            self.assertIn("goals", self.run_cli(*args, "evidence", ok=False).stderr)
            plan = {"goal": "Identify roles", "assumption": "Examples are enough", "probe": "Remove roles",
                    "requirements": [{"id": "a", "source": "brief 1", "criterion": "roles", "file": "presentation.pptx"}]}
            self.write(project, "goals.json", plan)
            state = json.loads(self.run_cli(*args, "evidence").stdout)
            self.assertEqual(state["goals_sha256"], hashlib.sha256((project/"goals.json").read_bytes()).hexdigest())
            self.write(project, "goals.json", dict(plan, goal="Just one example"))
            self.assertIn("goals changed", self.run_cli(*args, "narrative", ok=False).stderr)
            self.write(project, "goals.json", plan)
            self.run_cli(*args, "narrative")

    def test_contract_rejects_blank_claims_and_reduced_scope(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            digest = self.goal_fixture(project, "slide-contract")
            spec = json.loads((project / "slide-spec.json").read_text())
            args = [sys.executable, str(VALIDATE), "--spec", str(project / "slide-spec.json"),
                    "--goals", str(project / "goals.json"), "--expect-goals", digest]
            def run():
                self.write(project, "slide-spec.json", spec)
                return subprocess.run(args, text=True, capture_output=True)
            self.assertEqual(run().returncode, 0)
            spec["slides"][0]["claim"] = "   "
            self.assertIn("nonempty claim", run().stdout)
            spec["slides"][0].update(claim="An example", goal_ids=[])
            self.assertIn("unmatched goal IDs", run().stdout)

    def test_vertical_slice_requires_approved_checks_and_risk_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            self.goal_fixture(project, "vertical-slice", [
                {"slide_id": "S01", "risk_families": []},
                {"slide_id": "S02", "risk_families": ["loop"]},
                {"slide_id": "S03", "risk_families": []},
                {"slide_id": "S04", "risk_families": ["dense-table"]},
            ])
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

    def test_direct_contract_inherits_and_cannot_silently_skip_handoff(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            digest = self.goal_fixture(folder, "slide-contract")
            spec = folder / "slide-spec.json"
            def check(*args):
                cp = subprocess.run([sys.executable, "-X", "utf8", str(VALIDATE),
                                     "--spec", str(spec), *args], text=True,
                                    capture_output=True, encoding="utf-8")
                return cp.returncode, json.loads(cp.stdout)
            self.assertEqual(check()[1]["goal_status"], "MAPPED_ONLY")
            content = json.loads(spec.read_text())
            content["slides"][0]["goal_ids"] = []
            self.write(folder, spec.name, content)
            self.assertIn("design", str(check()[1]["issues"]))
            self.goal_fixture(folder, "slide-contract")
            self.assertEqual(check()[0], 0)
            self.write(folder, "qa/intake.json", {"goals": digest, "scope": ["design", "roles"]})
            self.assertIn("roles", str(check("--expect-goals", digest)[1]["issues"]))
            self.write(folder, "qa/intake.json", {"goals": digest, "scope": ["design"]})
            self.assertEqual(check()[0], 0)
            self.write(folder, "qa/independent-criteria.json", {"ids": ["design", "roles"]})
            self.assertIn("roles", str(check()[1]["issues"]))
            (folder / "goals.json").unlink()
            self.assertEqual(check()[0], 2)

    def test_external_copy_and_first_intake_are_checked_by_content(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            project = root / "project"
            digest = self.goal_fixture(project, "slide-contract")
            copy = self.write(root, "original.json", (project / "goals.json").read_bytes())
            args = [sys.executable, str(VALIDATE), "--spec", str(project / "slide-spec.json"),
                    "--goals", str(copy), "--expect-goals", digest]
            def run():
                return subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(run().returncode, 0)
            self.write(project, "workflow-state.json", {"current_stage": "intake", "history": []})
            self.assertEqual(run().returncode, 0)
            copy.write_bytes(copy.read_bytes() + b" ")
            self.assertNotEqual(run().returncode, 0)
            copy.write_bytes((project / "goals.json").read_bytes())
            self.write(project, "workflow-state.json", {"current_stage": "slide-contract", "history": []})
            self.assertNotEqual(run().returncode, 0)
            state = self.write(project, "workflow-state.json", "{")
            audit = self.run_cli("audit", "--project", project, ok=False)
            self.assertEqual(audit.returncode, 2)
            self.assertIn("workflow-state.json", json.loads(audit.stdout)["reason"])
            self.assertEqual(state.read_text(), "{")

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
            self.assertEqual(json.loads(cp.stdout)["status"], "STRUCTURE_ONLY")

    def prepare_ship(self, project, stage, *, body="checked records", hidden=False, hide_box=False, hide_group=False):
        digest = self.goal_fixture(project, stage)
        self.write(project, "qa/pass2/montage.png", b"png")
        deck = project / "presentation.pptx"
        with ZipFile(deck, "w") as z:
            z.writestr("ppt/presentation.xml", '<p:presentation xmlns:p="urn:p" xmlns:r="urn:r">'
                       '<p:sldIdLst><p:sldId r:id="r1"/></p:sldIdLst></p:presentation>')
            z.writestr("ppt/_rels/presentation.xml.rels",
                       '<Relationships><Relationship Id="r1" Type="urn:p/slide" Target="slides/slide8.xml"/></Relationships>')
            z.writestr("ppt/slides/slide8.xml",
                       f'<p:sld xmlns:p="urn:p" show="{int(not hidden)}"><p:cSld><p:spTree>'
                       '<p:sp><p:p><p:t>Roles</p:t></p:p></p:sp><p:grpSp>'
                       f'<p:nvGrpSpPr><p:cNvPr hidden="{int(hide_group)}"/></p:nvGrpSpPr>'
                       f'<p:sp><p:nvSpPr><p:cNvPr hidden="{int(hide_box)}"/></p:nvSpPr>'
                       f'<p:p><p:t>{body}</p:t></p:p></p:sp></p:grpSp></p:spTree></p:cSld></p:sld>')
            z.writestr("ppt/notesSlides/notesSlide8.xml", "checked records")
            z.writestr("ppt/slides/slide1.xml", "checked records")
        actual = hashlib.sha256(deck.read_bytes()).hexdigest()
        self.write(project, "qa/goal-evidence.json", {
            "goals_sha256": digest, "probe_result": "The title alone omits the responsibility",
            "results": [{"id": "design", "location": "S01", "observed": "a role was explained",
                         "status": "PASS", "sha256": actual}],
        })
        return actual

    def test_only_referenced_nonhidden_slides_count_and_current_evidence_is_required(self):
        with tempfile.TemporaryDirectory() as td:
            project = Path(td)
            def ship():
                self.write(project, "qa/pass2/qa-report.md", self.report("PASS", sha))
                return self.run_cli("advance", "--project", project, "--to", "ship", ok=False)
            sha = self.prepare_ship(project, "fix-loop", hidden=True)
            self.assertIn("hidden", ship().stderr)
            for setting in ("hide_box", "hide_group"):
                sha = self.prepare_ship(project, "fix-loop", **{setting: True})
                self.assertIn("required text missing", ship().stderr)
            sha = self.prepare_ship(project, "fix-loop", body="Roles")
            self.assertIn("required text missing", ship().stderr)
            sha = self.prepare_ship(project, "fix-loop")
            proof = json.loads((project / "qa/goal-evidence.json").read_text())
            proof["results"][0]["sha256"] = "a" * 64
            self.write(project, "qa/goal-evidence.json", proof)
            self.assertIn("artifact changed", ship().stderr)
            sha = self.prepare_ship(project, "fix-loop")
            self.assertEqual(ship().returncode, 0)
            self.write(project, "qa/goal-evidence.json", dict(proof, results=[]))
            self.assertNotEqual(self.run_cli("audit", "--project", project, ok=False).returncode, 0)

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
                "PRESENTATION_DESIGN.md", "qa-report.md", "qa/pass1/qa-report.md", "qa/fix-log.md",
                "speaker-timing.json", "assets/a", "data/a", "src/a",
            ):
                self.write(project, rel, "fixture")

            def validate(*extra):
                return subprocess.run(
                    [sys.executable, "-X", "utf8", str(DELIVERY), str(project), "--output", str(project / "manifest.json"), *extra],
                    text=True, capture_output=True, encoding="utf-8",
                )

            self.write(project, "qa/pass2/qa-report.md", self.report("PASS", sha))
            success = validate()
            self.assertEqual(success.returncode, 0, success.stdout + success.stderr)
            self.assertEqual(json.loads(success.stdout)["status"], "BUNDLE_ONLY")
            digest = json.loads((project / "workflow-state.json").read_text())["goals_sha256"]
            checked = validate("--expect-goals", digest, "--require-id", "design")
            self.assertEqual(checked.returncode, 0)
            self.assertEqual(json.loads(checked.stdout)["status"], "PASS")
            self.write(project, "qa/intake.json", {"goals": digest, "scope": ["design", "extra"]})
            self.assertIn("extra", validate().stdout)
            self.write(project, "qa/intake.json", {"goals": digest, "scope": ["design"]})
            self.assertEqual(validate().returncode, 0)
            self.assertIn("omitted from original plan", validate("--require-id", "roles").stdout)
            self.assertIn("handoff digest", validate("--expect-goals", "0" * 64).stdout)
            self.write(project, "workflow-state.json", b"{malformed")
            self.write(project, "qa/pass2/qa-report.md", b"\xff")
            blocked = validate()
            self.assertNotEqual(blocked.returncode, 0, blocked.stdout)
            report = json.loads((project / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "BLOCK")
            self.assertEqual({i["path"] for i in report["issues"]}, {"workflow-state.json", "qa/pass2/qa-report.md"})

    def test_partial_or_duplicate_independent_ids_are_not_full_coverage(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            sha = self.prepare_ship(p, "ship")
            self.write(p, "qa/pass2/qa-report.md", self.report("PASS", sha))
            for rel in ("presentation.pdf", "brief.md", "sources.md", "claim-evidence-map.md",
                        "storyline.md", "PRESENTATION_DESIGN.md", "qa/pass1/qa-report.md",
                        "qa/fix-log.md", "speaker-timing.json", "assets/a", "data/a", "src/a"):
                self.write(p, rel, "fixture")
            goals = json.loads((p / "goals.json").read_text())
            goals["requirements"].append(dict(goals["requirements"][0], id="roles", contains=["Roles"]))
            digest = hashlib.sha256(self.write(p, "goals.json", goals).read_bytes()).hexdigest()
            state = json.loads((p / "workflow-state.json").read_text())
            self.write(p, "workflow-state.json", dict(state, goals_sha256=digest))
            spec = json.loads((p / "slide-spec.json").read_text())
            spec["slides"][0]["goal_ids"].append("roles")
            self.write(p, "slide-spec.json", spec)
            proof = json.loads((p / "qa/goal-evidence.json").read_text())
            proof["results"].append(dict(proof["results"][0], id="roles"))
            self.write(p, "qa/goal-evidence.json", dict(proof, goals_sha256=digest))
            cmd = [sys.executable, str(DELIVERY), str(p), "--output", str(p / "manifest.json"),
                   "--expect-goals", digest, "--require-id", "design"]
            partial = json.loads(subprocess.check_output(cmd + ["--require-id", "design"]))
            self.assertEqual(partial["status"], "BUNDLE_ONLY")
            self.assertEqual(partial["missing_independent_ids"], ["roles"])
            complete = json.loads(subprocess.check_output(cmd + ["--require-id", "roles"]))
            self.assertEqual(complete["status"], "PASS")
            self.assertEqual(complete["missing_independent_ids"], [])

    def test_delivery_rejects_non_self_contained_bundle(self):
        with tempfile.TemporaryDirectory() as td:
            cp=subprocess.run([sys.executable,str(DELIVERY),td,"--output",str(Path(td)/"manifest.json")],text=True,capture_output=True)
            self.assertNotEqual(cp.returncode,0); self.assertIn("missing required file",cp.stdout)


if __name__ == "__main__":
    unittest.main()
