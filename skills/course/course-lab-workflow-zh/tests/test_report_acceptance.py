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


class Bindings(unittest.TestCase):
    @staticmethod
    def problem(words, decision=None, source=None):
        templates = {key: [key + "为{value}秒", "两组均为{value}秒"] for key in ("东", "西")}
        shared = dict(page=1, quote=words)
        body = dict(decision=dict(page=1, quote=decision or words),
                    claims={key: shared for key in templates})
        text = source or words + (decision or "")
        return trace.bound_problem(templates, {"东": "3", "西": "4"}, body, text, [text], [], [])

    def test_reorder_is_not_swap(self):
        self.assertIsNone(self.problem("西为4秒，东为3秒。"))
        self.assertIn("not attached", self.problem("东为4秒，西为3秒。"))

    def test_same_number_must_belong_to_both_entities(self):
        b = {"a": ["甲为{value}", "甲乙均为{value}"], "b": ["乙取{value}", "甲乙均为{value}"]}
        def run(q):
            return trace.bound_problem(b, {"a": "7", "b": "7"}, {"decision": dict(page=1, quote=q)},
                                       q, [q], [], [])
        self.assertIn("not attached", run("甲为7"))
        self.assertIsNone(run("甲乙均为7"))
        self.assertIsNone(run("甲为7，乙取7"))

    def test_reject_conflicting_claims_allow_summary(self):
        good = "东为3秒，西为4秒。"
        self.assertIsNone(self.problem(good, "前一组耗时更短。"))
        self.assertIn("conflicting", self.problem(good, "本次东为4秒，西为3秒。"))
        self.assertIn("conflicting", self.problem("上轮" + good + "本次东为4秒，西为3秒。"))
        self.assertIn("conflicting", self.problem("两组均为3秒。两组均为4秒。"))

    def test_compound_unit_and_quote_truncation(self):
        for suffix in ("/辆", "／人", "∕辆", "⁄人", "²", "·人"):
            self.assertIn("not attached", self.problem(f"东为3秒{suffix}，西为4秒。"))
            self.assertIn("truncates", self.problem("东为3秒，西为4秒", source=f"东为3秒，西为4秒{suffix}"))
        self.assertIsNone(self.problem("东为3秒，西为4秒。", source="东为3秒，西为4秒。每轮复测。"))

    def test_wrong_unit_on_summary_page_and_compact_si_units(self):
        self.assertIn("conflicting", self.problem("东为3秒，西为4秒。", "东为3毫秒，西为4秒。"))
        pattern = ["position={value}m"]
        for text in ("position=3 mm", "position=3m/s", "position=3 cm"):
            self.assertNotIn("3", list(trace.quoted_numbers(text, pattern)))
        self.assertEqual(list(trace.quoted_numbers("position=3 m and rising", pattern)), ["3"])
        self.assertTrue(trace.quotation_matches("3 m and rising", "3m"))
        self.assertFalse(trace.quotation_matches("3 mm and rising", "3m"))

    def test_chinese_fullwidth_colon_has_the_same_unit_check(self):
        for mark in (":", "："):
            key = ["时间" + mark + "{value}秒"]
            self.assertEqual(list(trace.quoted_numbers("时间" + mark + "3秒", key)), ["3"])
            self.assertEqual(list(trace.quoted_numbers("时间" + mark + "3毫秒", key)), [None])

    def test_word_unit_matches_across_runs_but_stops_at_a_paragraph(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "unit.docx"
            for middle, expected in [("</w:p><w:p>", True), ("", False)]:
                save_word(path, "<w:p><w:r><w:t>3 m</w:t></w:r>" + middle
                          + "<w:r><w:t>m Note</w:t></w:r></w:p>")
                raw, _ = trace.word(path, raw=True)
                self.assertEqual(trace.quotation_matches(raw, "3m"), expected)
                self.assertEqual(trace.word(path)[0], "3mmNote")

    @unittest.skipIf(pdf is None, "needs PyMuPDF")
    def test_rectangle_cells_keep_all_visible_sides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "table.pdf"
            with pdf.open() as doc:
                page = doc.new_page()
                for j, words in enumerate((("A", "B"), ("3", "4"))):
                    for i, text in enumerate(words):
                        x, y = 20 + 80*i, 30 + 40*j
                        page.draw_rect((x, y, x+80, y+40), color=(0, 0, 0))
                        page.insert_text((x+10, y+20), text)
                doc.save(str(path))
            header, data = next(iter(trace.pdf_lines(path)))
            self.assertEqual(header[1], [20, 100, 180])
            self.assertTrue(trace.middle_rule(["A", "B"], [[header, data]]))
            head, cells = trace.cell_boxes(header, ["A", "B"]), trace.cell_boxes(data, ["3", "4"])
            self.assertTrue(trace.aligned(head, cells, data[1]))
            self.assertFalse(trace.aligned([head[0], (85, 91)], cells, data[1]))
            self.assertFalse(trace.aligned(head, [cells[0], (190, 201)], data[1]))

    def test_grid_bounds_include_outer_rules_and_header_cells(self):
        dividers = [25, 95, 180]
        head = [(50, 80), (112, 155)]
        boxes = [(45, 64), (150, 170)]
        self.assertTrue(trace.aligned(head, boxes, dividers))
        self.assertFalse(trace.aligned(head, [(45, 64), (188, 200)], dividers))
        self.assertFalse(trace.aligned([(50, 80), (87, 102)], boxes, dividers))
        self.assertFalse(trace.aligned([(16, 20), (112, 155)], boxes, dividers))

    def test_visible_separator_must_span_the_text(self):
        head = [(15, 20, "A"), (45, 52, "B")]
        for present, rules in [(True, [(13, 5, 32), (13, 32.2, 75)]),
                               (False, [(13, 5, 32), (13, 42, 75)]),
                               (False, [(27, 5, 80)]), (False, [])]:
            page = [(head, [], 10, rules), ([(24, 26, "7")], [], 22, rules)]
            self.assertEqual(trace.middle_rule(["A", "B"], [page]), present)

    def test_boundary_and_coordinate_pair(self):
        pattern = ["(1,2)结果为{value}"]
        self.assertEqual(list(trace.quoted_numbers(trace.numeric_text("(1, 2) 结果为−3.12%"), pattern)),
                         ["-3.12%"])
        for text in ("-3", "1,003", "1e-3", "1/3", "3%", "3.1"):
            self.assertNotIn("3", trace.quoted_numbers("(1,2)结果为" + text, pattern))

    def test_table_key_and_page_geometry(self):
        row = {"site": "X"}
        pos = {"row": row, "column": "total"}
        tbl = [["site", "total", "rate"], ["X", "3", "4"]]
        header = ([(10, 20, "site"), (40, 60, "total"), (120, 140, "rate")], [])
        def match(x=130, rules=(), rects=None, quote="X 3 4"):
            data = ([(12, 18, "X"), (50, 58, "3"), (x, x+8, "4")], rules)
            return trace.cell_problem(pos, "3", rects or [tbl], [header, data], quote)
        self.assertIsNone(match())
        self.assertIsNone(match(125, [30, 100]))
        self.assertIn("positions", match(66))
        self.assertIn("positions", match(94, [30, 105]))
        self.assertIn("ambiguous", match(rects=[tbl, tbl]))
        self.assertIn("omits", match(quote="X 3"))
        self.assertIn("wrong value", match(rects=[[tbl[0], ["X", "4", "3"]]]))

    def test_adjacent_cells_and_split_header(self):
        row = ([(5, 13, "A"), (20, 28, "B"), (40, 48, "3"), (60, 68, "4")], [])
        self.assertEqual(trace.cell_boxes(row, ["AB", "3", "4"]), [(5, 28), (40, 48), (60, 68)])
        self.assertIsNone(trace.cell_boxes(([(5, 25, "34")], []), ["3", "4"]))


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

    def bind_calculation(self):
        self.output = self.root / "calculation.json"
        self.spec["calculation"] = dict(method="按组核对分母并复算", inputs=[self.log.name],
                                        output=self.output.name)
        self.proof = dict(method=self.spec["calculation"]["method"],
                          inputs={self.log.name: fixtures.plan.digest(self.log)}, values=["3"])
        self.save_calculation()

    def save_calculation(self):
        dump(self.output, {"P": self.proof})
        self.r["evidence"][self.output.name] = fixtures.plan.digest(self.output)

    def test_real_but_truncated_decision(self):
        self.bind_calculation()
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        self.cite["decision"]["quote"] = "The result is"
        self.block("missing a recomputed value")

    def test_coverage_lists_the_points_not_checked_for_values(self):
        def coverage():
            return next(iter(self.run_cli()["report_trace"].values()))
        self.assertEqual(coverage()["no_value_check"], ["P"])
        self.bind_calculation()
        report = coverage()
        self.assertEqual(report["value_checks_requested"], ["P"])
        self.assertEqual(report["no_value_check"], [])

    def test_method_must_match_the_frozen_plan(self):
        self.bind_calculation()
        self.proof["method"] = "直接平均每批均值"
        self.save_calculation()
        self.block("recomputation method differs")

    def test_all_recomputed_values_must_be_present(self):
        self.bind_calculation()
        self.proof["values"].append("4")
        self.save_calculation()
        self.block("missing a recomputed value")

    def named(self):
        self.bind_calculation()
        self.p["acceptance"]["coverage"] = "named"
        self.spec["calculation"]["targets"] = ["correct count"]
        self.proof["values"] = {"correct count": "3"}
        self.save_calculation()

    def bound(self):
        self.named()
        self.p["acceptance"]["coverage"] = "bound"
        self.spec["calculation"]["bindings"] = {"correct count": ["The result is {value}"]}

    def test_bound_cli_requires_declared_bindings(self):
        self.named()
        self.assertIn("require-bindings", str(self.run_cli("--require-bindings")["errors"]))
        self.bound()
        self.assertEqual(self.run_cli("--require-bindings")["status"], "REPORT_TRACE_OK")
        self.assertEqual(self.run_cli("--require-coverage")["status"], "REPORT_TRACE_OK")
        self.assertIn("require-bindings", str(self.run_cli("--require-bindings", "--structure-only")["errors"]))
        self.p["acceptance"]["coverage"] = "named"
        self.block("cannot downgrade")

    def test_bound_rejects_generic_number_and_wrong_object(self):
        self.bound()
        group = self.spec["calculation"]["bindings"]
        for invalid in [["{value}"], ["count {value} / {value}"], ["count {other}"], [],
                        dict(row={"label": "item"}, column="label")]:
            with self.subTest(invalid=invalid):
                group["correct count"] = invalid
                self.block("freeze a local context")
        group["correct count"] = ["My result is {value}"]
        self.block("not attached")

    def test_bound_label_requires_numeric_token(self):
        self.bound()
        self.proof["values"]["correct count"] = "The result is 3"
        self.save_calculation()
        self.block("one numeric token")

    def test_bound_citation_cannot_claim_wrong_page_or_unknown_label(self):
        self.bound()
        self.cite["claims"] = {"not a target": dict(page=1, quote="The result is 3")}
        self.block("unexpected or invalid")
        self.cite["claims"] = {"correct count": dict(page=1, quote="The result is 3")}
        self.block("quotation missing")
        self.cite["claims"]["correct count"]["page"] = 2
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        self.answer["verdict"] = "gap"
        self.block("independent reader")

    def test_bound_rejects_cell_that_ends_in_a_nested_table(self):
        self.bound()
        for tail in ("", "<w:p/>"):
            nested = table("Outer").replace("</w:tc>", table("Inner") + tail + "</w:tc>")
            save_word(self.docx, self.fixed + nested + self.ops)
            if tail:
                self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
            else:
                self.block("paragraph after a nested")

    def test_complete_and_broken_three_line_table(self):
        self.bound()
        rule = '<w:tcBorders><w:bottom w:val="single" w:color="000000"/></w:tcBorders>'
        head = table("Label", edges=("top", "bottom"))
        data = table("row")
        grid = head.replace("<w:tcPr>", "<w:tcPr>" + rule).replace(
            "</w:tbl>", data[data.index("<w:tr>"):])
        save_word(self.docx, self.fixed + grid + self.ops)
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        alt = grid.replace(rule, "").replace("<w:tcPr>", "<w:tcPr>" + rule.replace("bottom", "top"))
        # Keep only the first data row's top, not a top border on every row.
        alt = alt.replace(rule.replace("bottom", "top"), "", 1)
        save_word(self.docx, self.fixed + alt + self.ops)
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        for variant, reason in ((grid.replace(rule, ""), "three-line table"),
                                (grid.replace("Label", ""), "empty header cell"),
                                (grid.replace("000000", "A8B5C1"), "border A8B5C1")):
            save_word(self.docx, self.fixed + variant + self.ops)
            self.block(reason)

    def test_named_record_works(self):
        self.named()
        result = self.run_cli("--require-coverage")
        self.assertEqual(result["status"], "REPORT_TRACE_OK")
        self.assertEqual(next(iter(result["report_trace"].values()))["named_targets"], {"P":["correct count"]})

    def test_missing_result_in_both_calculation_and_quote(self):
        self.named()
        self.spec["calculation"]["targets"].append("test count")
        self.block("missing=['test count']")

    def test_same_number_of_unrelated_labels(self):
        self.named()
        self.proof["values"] = {"wrong group": "3"}
        self.save_calculation()
        self.block("unexpected=['wrong group']")

    def test_names_are_distinct(self):
        self.named()
        for invalid in ([], ["todo"], ["count", " COUNT "], "count"):
            with self.subTest(invalid=invalid):
                self.spec["calculation"]["targets"] = invalid
                self.block("freeze distinct measurement")

    def test_named_plan_rejects_legacy_values(self):
        self.bind_calculation()
        self.p["acceptance"]["coverage"] = "named"
        self.block("freeze distinct measurement")
        self.spec["calculation"]["targets"] = ["correct count"]
        self.block("recomputation target set")

    def test_require_coverage_prevents_legacy_or_structure_only_pass(self):
        self.assertEqual(self.run_cli()["status"], "REPORT_TRACE_OK")
        self.assertIn("require-coverage", str(self.run_cli("--require-coverage")["errors"]))
        self.named()
        self.assertEqual(self.run_cli("--require-coverage", "--structure-only")["status"], "BLOCK")

    def test_manual_point_is_explicit_and_auditable(self):
        self.p["acceptance"]["coverage"] = "named"
        self.block("explain manual verification")
        self.spec["manual_reason"] = "非数值状态。读者按原步骤保存并重开，在同一记录核对选项。"
        report = self.run_cli("--require-coverage")
        self.assertEqual(report["status"], "REPORT_TRACE_OK")
        self.assertIn("P", next(iter(report["report_trace"].values()))["manual_review"])
        self.bind_calculation()
        self.block("cannot be marked as manual")

    def test_unknown_coverage_cannot_demote_the_plan(self):
        self.p["acceptance"]["coverage"] = "nmaed"
        self.block("acceptance.coverage")

    def test_recomputation_input_must_match(self):
        self.bind_calculation()
        self.log.write_text("site,n\nleft,3\nright,6\n", encoding="utf8")
        self.block("recomputation inputs")

    def test_recomputation_must_cover_primary_record(self):
        self.bind_calculation()
        self.spec["calculation"]["inputs"] = ["different.csv"]
        self.block("freeze recomputation")

    def test_count_must_not_match_inside_another_number(self):
        self.bind_calculation()
        check = trace.check_calculation
        def read_json(p):
            return json.loads(p.read_text(encoding="utf8"))
        evidence = {**self.r["evidence"], self.log.name: fixtures.plan.digest(self.log)}
        for wrong in ("13", "3.1", "0.3", "3,000", "-3", "−3", "1/3", "3/7", "3%", "3e-4", "1E3"):
            with self.subTest(wrong=wrong):
                self.assertTrue(check(self.spec["calculation"], "P", wrong, evidence, self.root, read_json))
        self.proof["values"] = ["3 kg"]
        self.save_calculation()
        self.block("missing a recomputed value")

    def test_signed_exponent_is_not_the_result(self):
        for value, text in (("-3", "1e-3"), ("−3", "1e−3"), ("0.21", "－0.21")):
            with self.subTest(value=value, text=text):
                self.assertTrue(self.check_values([value], text))

    def check_values(self, values, text, sources=()):
        self.bind_calculation()
        self.proof["values"] = values
        self.save_calculation()
        evidence = {**self.r["evidence"], self.log.name: fixtures.plan.digest(self.log)}
        return trace.check_calculation(self.spec["calculation"], "P", text, evidence, self.root,
                                       lambda p: json.loads(p.read_text(encoding="utf8")), sources)

    def test_quotes_must_not_start_inside_numbers_in_either_source(self):
        for value, quote, source in [("234", "234.", "Total is 1,234."),
                                     ("234", "Total is 1, 234.", "Total is 1,234."),
                                     ("-3", "-3.", "Difference is 1e-3."),
                                     ("3", "3", "The proportion was 3%.")]:
            for sources in ((quote, source), (source, quote)):
                with self.subTest(quote=quote, sources=sources):
                    self.assertIn("truncates a number", self.check_values([value], quote, sources))

    def test_spaced_list_in_source_and_claim(self):
        quote = "Count (1, 234)"
        self.assertIsNone(self.check_values(["1", "234"], quote, [quote, quote]))

    def test_list_and_threshold_are_valid_results(self):
        for values, text in [(["4", "3"], "shape (4, 3)"), (["0.20", "0.21"], "0.20, 0.21"),
                             (["<0.01"], "误差<0.01"), (["3", "300"], "(3, 300)"),
                             (["1e-3"], "结果为1e−3"), (["15,612.3/30,000"], "均值=15,612.3 / 30,000"), (["3"], "13项中有3项")]:
            with self.subTest(text=text):
                self.assertIsNone(self.check_values(values, text))

    def test_label_without_measurement_is_not_evidence(self):
        self.assertTrue(self.check_values(["Share"], "Share is"))

    def test_missing_recomputed_result(self):
        self.bind_calculation()
        del self.r["evidence"][self.output.name]
        self.block("missing recomputation output")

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
