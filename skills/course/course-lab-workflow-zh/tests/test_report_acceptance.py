"""Synthetic files only. Check failures for the intended reason, including the CLI."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

try:
    import pymupdf as pdf
except ImportError:
    try:
        import fitz as pdf
    except ImportError:
        pdf = None


def load(name, src):
    spec = importlib.util.spec_from_file_location(name, src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BASE = Path(__file__).resolve().parent
SCRIPTS = BASE.parent / "scripts"
trace = load("trace", SCRIPTS / "check_report_acceptance.py")
fixtures = load("planning_fixtures", BASE / "test_lab_plan.py")


def table(text, fill="", bold=True, color="000000", edges=("top", "left", "bottom", "right")):
    borders = "".join(f'<w:{k} w:val="single" w:color="000000"/>' for k in edges)
    shade = f'<w:shd w:fill="{fill}"/>' if fill else ""
    weight = "<w:b/>" if bold else ""
    return (f"<w:tbl><w:tblPr><w:tblBorders>{borders}</w:tblBorders></w:tblPr><w:tr>"
            f"<w:tc><w:tcPr>{shade}</w:tcPr><w:p><w:r><w:rPr>{weight}"
            f'<w:color w:val="{color}"/></w:rPr><w:t>{text}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>')


def save_word(dest, contents):
    body = f'<w:document xmlns:w="{trace.W[1:-1]}"><w:body>{contents}</w:body></w:document>'
    with ZipFile(dest, "w") as z:
        z.writestr("word/document.xml", body)


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf8")


class Integrity(unittest.TestCase):
    def test_real_category_values_are_not_review_verdicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "records.csv"
            f.write_text("状态,个数\n正常,0\n待确认,4\n", encoding="utf8")
            spec = dict(columns=["状态"], observe=["个数"], expected_key={"状态": "正常"})
            self.assertIsNone(trace.csv_row(f, spec, {"状态": "正常", "个数": "0"}))
            self.assertFalse(trace.meaningful("正常"))
            self.assertFalse(trace.meaningful("未核验"))

    def test_word_equation_interleaved_in_text_is_checked_in_order(self):
        fmt = load("report_format", SCRIPTS / "audit_report_format.py")
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "equation.docx"
            m = "http://schemas.openxmlformats.org/officeDocument/2006/math"
            save_word(f, f'<w:p xmlns:m="{m}"><w:r><w:t>before</w:t></w:r>'
                         '<m:oMath><m:r><m:t>X=2</m:t></m:r></m:oMath>'
                         '<w:r><w:t>after</w:t></w:r></w:p>')
            _, texts, *_ = fmt.read_word(f.read_bytes())
            self.assertEqual(trace.word(f)[0], "beforeX=2after")
            self.assertFalse(fmt.pair_flags(texts, "beforeX=2after"))
            self.assertTrue(fmt.pair_flags(texts, "beforeafter"))
            self.assertTrue(fmt.pair_flags(texts, "beforeX=3after"))

    def test_nested_table_checked_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "demo.docx"
            doc = table("source").replace("</w:tc>", table("extra", "9ABBFF") + "</w:tc>")
            save_word(f, doc)
            _, (outer, nested) = trace.word(f)
            self.assertEqual(trace.check_added(outer), {})
            self.assertEqual(trace.check_added(nested), {"shading 9ABBFF": 1})


@unittest.skipIf(pdf is None, "readback tests need PyMuPDF")
class ReportTests(unittest.TestCase):
    def setUp(self):
        base = fixtures.GateTests()
        self.addCleanup(base.doCleanups)
        base.setUp()
        self.root, self.p, self.r = base.root, base.p, base.r
        self.plan, self.results = self.root / "plan.json", self.root / "results.json"
        self.source = self.root / "blank.docx"
        self.docx, self.pdf = self.root / "paper.docx", self.root / "paper.pdf"
        self.log, self.receipt = self.root / "raw.csv", self.root / "reading.json"
        self.fixed = table("Course", color="0000FF")
        self.ops = "<w:p><w:r><w:t>Divide total by count. The result is 3.</w:t></w:r></w:p>"
        save_word(self.source, self.fixed)
        save_word(self.docx, self.fixed + table("New") + self.ops)
        with pdf.open() as d:
            d.new_page().insert_text((50, 50), "Divide total by count.")
            d.new_page().insert_text((50, 50), "The result is 3.")
            d.save(str(self.pdf))
        self.log.write_text("site,n\nleft,3\nright,4\n", encoding="utf8")
        self.p["inputs"][self.source.name] = fixtures.plan.digest(self.source)
        self.p["template"]["source"] = self.source.name
        self.mapping = dict(docx=self.docx.name, pdf=self.pdf.name, fixed_tables=[1])
        self.p["acceptance"] = dict(author="A", reports={"R": self.mapping})
        self.spec = dict(report="R", record=self.log.name, columns=["site"], observe=["n"],
                         expected_key={"site": "left"}, reject="分母取成了组数")
        self.p["points"][0]["show"] = self.spec
        self.cite = dict(action=dict(page=1, quote="Divide total by count"),
                         decision=dict(page=2, quote="The result is 3"))
        self.item = self.r["items"]["P"]
        self.item.update(evidence=self.log.name, row=dict(site="left", n="3"), body=self.cite)
        self.r.update(reader_record=self.receipt.name)
        self.answer = dict(verdict="supported", page=1, answer="Divide by two samples to get three.")
        self.note = dict(findings={"P": self.answer})
        self.record = dict(reader="B", reports={"R": self.note})

    def run_cli(self, *flags, stale=False):
        dump(self.plan, self.p)
        self.r["plan_sha256"] = fixtures.plan.digest(self.plan)
        self.note.update(pdf_sha256="stale" if stale else fixtures.plan.digest(self.pdf),
                         docx_sha256=fixtures.plan.digest(self.docx))
        dump(self.receipt, self.record)
        for f in (self.receipt, self.docx, self.pdf, self.log):
            self.r["evidence"][f.name] = fixtures.plan.digest(f)
        dump(self.results, self.r)
        run = subprocess.run([sys.executable, "-B", str(SCRIPTS / "check_lab_plan.py"), str(self.plan),
                              "--stage", "accept", "--results", str(self.results), *flags],
                             capture_output=True, text=True)
        self.assertIn(run.returncode, (0, 1), run.stdout + run.stderr)
        response = json.loads(run.stdout)
        self.assertEqual(response["status"] == "BLOCK", bool(run.returncode))
        return response

    def block(self, phrase, **kwargs):
        result = self.run_cli(**kwargs)
        self.assertEqual(result["status"], "BLOCK", result)
        self.assertIn(phrase, str(result["errors"]))

    def test_authorized_blue_fixed_title_and_plain_added_table(self):
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")

    def test_structure_only_is_explicitly_unassessed(self):
        del self.p["acceptance"]
        self.block("acceptance.reports")
        self.assertEqual(self.run_cli("--structure-only")["report_trace"], "NOT_ASSESSED")

    def test_raw_keys_do_not_inherit_reader_placeholder_rules(self):
        self.log.write_text("通过,n\n正常,3\n", encoding="utf8")
        self.spec.update(columns=["通过"], expected_key={"通过": "正常"})
        self.item["row"] = {"通过": "正常", "n": "3"}
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")

    def test_undeclared_counterexample(self):
        self.spec.pop("reject")
        self.block("counterexample")

    def test_blue_header(self):
        save_word(self.docx, self.fixed + table("New", "EAF0F5") + self.ops)
        self.block("shading EAF0F5")

    def test_cannot_protect_an_added_table_by_switching_ordinals(self):
        self.mapping["fixed_tables"] = [2]
        save_word(self.docx, self.fixed + table("Course", "EAF0F5") + self.ops)
        self.block("template table mapping")

    def test_template_color_cannot_be_removed(self):
        save_word(self.docx, table("Course") + table("New") + self.ops)
        self.block("template table mapping")

    def test_fill_blank_while_preserving_original_label(self):
        save_word(self.source, table("Course: ____"))
        self.p["inputs"][self.source.name] = fixtures.plan.digest(self.source)
        save_word(self.docx, table("Course: Biology") + table("New") + self.ops)
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        save_word(self.docx, table("School: Biology") + table("New") + self.ops)
        self.block("template table mapping")

    def test_missing_border_or_header_emphasis(self):
        save_word(self.docx, self.fixed + table("New", edges=["top"], bold=False) + self.ops)
        errors = str(self.run_cli()["errors"])
        self.assertIn("missing outer border", errors)
        self.assertIn("header bold", errors)

    def test_misplaced_or_deleted_action(self):
        self.cite["action"]["page"] = 2
        self.block("quotation not found")
        self.cite["action"]["page"] = 1
        save_word(self.docx, self.fixed + table("New"))
        self.block("quotation not found")

    def test_duplicate_quote_cannot_double_as_a_decision(self):
        self.cite["decision"] = self.cite["action"]
        self.block("distinguish")

    def test_true_flags_and_hashes_cannot_hide_misassigned_record(self):
        self.item["evidence"] = "results.txt"
        self.block("primary record")

    def test_other_valid_sample_cannot_answer_this_question(self):
        self.item["row"] = {"site": "right", "n": "4"}
        self.block("different object")

    def test_dynamic_selection_requires_a_rule(self):
        self.spec.pop("expected_key")
        self.block("bind known key")
        self.spec["key_rule"] = "独立查找首次满足条件的一行。"
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")

    def test_duplicate_elsewhere_is_still_detected(self):
        self.log.write_text("site,n\nleft,3\nright,4\nright,4\n", encoding="utf8")
        self.block("duplicate CSV key")

    def test_no_silent_csv_value_substitution(self):
        self.item["row"]["n"] = "4"
        self.block("no matching CSV observation")

    def test_readback_must_follow_the_actual_document_version(self):
        self.block("another document version", stale=True)

    def test_unknown_or_missing_readback_is_blocking(self):
        self.answer["verdict"] = "gap"
        self.block("independent reader")
        self.answer.update(verdict="supported", answer="未核验")
        self.block("independent reader")
        self.r.pop("reader_record")
        self.block("missing hashed")

    def test_no_self_review(self):
        self.record["reader"] = " a "
        self.block("independent of the author")


if __name__ == "__main__":
    unittest.main()
