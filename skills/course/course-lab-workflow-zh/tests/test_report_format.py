"""Regression cases use synthetic files only. Run from the skill package root."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

try:
    import pymupdf
    from PIL import Image
except ImportError:
    pymupdf = None

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "audit_report_format.py"


@unittest.skipUnless(pymupdf, "format regression requires PyMuPDF and Pillow")
class FormatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.root / "teacher.pdf"
        self.pdf = self.root / "report.pdf"
        self.docx = self.root / "report.docx"
        self.make_pdf(self.base, body="")
        self.make_pdf(self.pdf)
        self.make_docx()

    def make_pdf(self, target, *, heading=(0, 0, 1), note=(1, 0, 0), body="answer",
                 color=(0, 0, 0), fill=None, screenshot=False):
        with pymupdf.open() as pdf:
            p = pdf.new_page()
            if fill:
                p.draw_rect((20, 72, 135, 97), color=None, fill=fill)
            for n, (text, rgb) in enumerate((("Title", heading), ("Hint", note), (body, color))):
                p.insert_text((35, 30 + 30*n), text, color=rgb)
            if screenshot:
                p.insert_image((50, 110, 150, 160), stream=self.image())
            pdf.save(target)

    @staticmethod
    def image():
        raw = io.BytesIO()
        Image.new("RGB", (200, 100), "orange").save(raw, format="PNG")
        return raw.getvalue()

    def make_docx(self, *, height=100, ref="rId9", props="", body="answer", images=True, empty="", mark=""):
        def drawing(x, y, left):
            return f'''<w:drawing><wp:inline><wp:extent cx="{x}" cy="{y}"/>
              <a:blip r:embed="{ref}"/><a:srcRect l="{left}"/></wp:inline></w:drawing>'''
        shapes = drawing(200, 100, 0) + drawing(100, height, 50000) if images else ""
        xml = f'''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
          xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
          xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
          <w:body><w:p><w:r><w:t>Title</w:t></w:r></w:p><w:p><w:r><w:t>Hint</w:t></w:r></w:p>
          <w:tbl><w:tr><w:tc><w:p><w:pPr><w:spacing w:line="340"/>{mark}</w:pPr>{empty}
          <w:r><w:rPr><w:rFonts w:ascii="Times New Roman"/><w:sz w:val="21"/>{props}</w:rPr>
          <w:t>{body}</w:t>{shapes}</w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>'''
        with ZipFile(self.docx, "w") as z:
            z.writestr("word/document.xml", xml)
            z.writestr("word/_rels/document.xml.rels",
                       '<Relationships><Relationship Id="rId9" Target="media/image12.png"/></Relationships>')
            z.writestr("word/media/image12.png", self.image())

    def audit(self, expected=1, rules=None):
        args = []
        if rules is not None:
            path = self.root / 'rules.json'
            path.write_text(json.dumps(rules), encoding='utf-8')
            args = ['--rules', str(path)]
        p = subprocess.run([sys.executable, str(SCRIPT), "--docx", str(self.docx),
                            "--pdf", str(self.pdf), "--template-pdf", str(self.base), *args],
                           capture_output=True, encoding="utf-8")
        self.assertEqual(p.returncode, expected, p.stderr + p.stdout[:500])
        data = json.loads(p.stdout)
        self.assertNotIn("answer", p.stdout)
        return data

    def test_fixed_colors_screenshot_and_reused_crop(self):
        self.make_pdf(self.pdf, screenshot=True)
        a = self.audit(0)
        self.assertEqual(a["status"], "NO_AUTOMATIC_FLAGS")
        self.assertEqual(a["pdf"]["colors"], {"000000": 6, "0000FF": 5, "FF0000": 4})
        self.assertEqual([i["expected"] for i in a["images"]], [2, 1])
        self.assertEqual(a["paragraphs"][2]["spacing"]["line"], "340")
        self.assertIn("Times New Roman", str(a["paragraphs"][2]))
        self.assertTrue(a["manual_checks"])

    def test_exponent_split_across_lines_needs_visual_review(self):
        self.make_docx(body="7 s²")
        self.make_pdf(self.pdf, body="7 s²")
        self.assertNotIn("line_initial_script", self.audit(0)["flags"])
        self.make_pdf(self.pdf, body="7 s\n²")
        flags = self.audit()["flags"]
        self.assertNotIn("text_pair", flags)
        self.assertEqual(flags["line_initial_script"][0]["page"], 1)

    def test_styled_detached_digit_needs_review(self):
        digits = ('7 m</w:t></w:r><w:r><w:rPr><w:vertAlign w:val="superscript"/>'
                  '</w:rPr><w:t>2')
        self.make_docx(body=digits)
        self.make_pdf(self.pdf, body="7 m2")
        self.assertNotIn("line_initial_script", self.audit(0)["flags"])
        self.make_pdf(self.pdf, body="7 m\n2")
        self.assertEqual(self.audit()["flags"]["line_initial_script"][0]["page"], 1)

    def test_template_line_is_not_an_unreadable_picture(self):
        self.make_docx(props='<w:pict xmlns:v="urn:schemas-microsoft-com:vml"><v:line/></w:pict>')
        self.assertEqual(len(self.audit(0)["images"]), 2)

    def test_legacy_image_is_not_silently_ignored(self):
        self.make_docx(props='<w:pict xmlns:v="urn:schemas-microsoft-com:vml"><v:imagedata/></w:pict>')
        self.assertIsNone(self.audit()["images"][0]["ok"])

    def test_extra_text_and_shading(self):
        self.make_pdf(self.pdf, color=(0.2, 0.3, 0.4), fill=(0.9, 0.8, 0.7))
        a = self.audit()
        self.assertIn("text_color", a["flags"])
        self.assertIn("vector_color", a["flags"])

    def test_same_palette_extra_colored_answer(self):
        self.make_pdf(self.pdf, color=(0, 0, 1))
        self.assertIn("text_color", self.audit()["flags"])

    def test_lost_fixed_color(self):
        self.make_pdf(self.pdf, note=(0, 0, 0))
        self.assertIn("FF0000", self.audit()["flags"]["text_color"])

    def test_invisible_markup_requires_review(self):
        self.make_docx(props='<w:highlight w:val="yellow"/><w:shd w:fill="FFBBAA"/>')
        self.assertIn("xml_decoration", self.audit()["flags"])

    def test_stale_export_even_when_words_present(self):
        self.make_pdf(self.pdf, body="answer extra")
        self.assertIn("text_pair", self.audit()["flags"])

    def test_missing_paragraph(self):
        self.make_docx(body="changed")
        self.assertIn("text_pair", self.audit()["flags"])

    def test_stretch_after_crop(self):
        self.make_docx(height=120)
        self.assertEqual(self.audit()["images"][1]["ok"], False)

    def test_unknown_image_does_not_pass(self):
        self.make_docx(ref="missing")
        self.assertIsNone(self.audit()["images"][0]["ok"])

    def test_direct_role_rule_mismatch(self):
        rule = {"p": [3], "rFonts": {"ascii": "Times New Roman"},
                "sz": {"val": "21"}, "spacing": {"line": "340"}}
        self.assertEqual(self.audit(0, {"body": rule})["roles"], {"body": 1})
        rule.update(rFonts={"ascii": "Arial"}, sz={"val": "24"}, spacing={"line": "240"})
        self.assertEqual(set(self.audit(1, {"body": rule})["flags"]["role"]["body"]["3"]),
                         {"rFonts", "sz", "spacing"})

    def test_missing_and_inherited_roles_are_not_black_by_default(self):
        result = self.audit(1, {"body": {"p": [1, 777], "color": {"val": "000000"}}})
        self.assertEqual(result["flags"]["role"]["body"], {"1": ["color"], "777": ["missing"]})

    def test_empty_role_policy_is_rejected(self):
        self.assertEqual(self.audit(2, {"body": {"p": []}})["status"], "ERROR")

    def test_colored_empty_run_in_table(self):
        self.make_docx(empty='<w:r><w:rPr><w:color w:val="172B40"/></w:rPr></w:r>')
        self.assertEqual(self.audit()["flags"]["empty_run_color"], [3])

    def test_nonprinting_paragraph_mark_is_inventoried_separately(self):
        self.make_docx(mark='<w:rPr><w:color w:val="FF00FF"/></w:rPr>')
        result = self.audit(0)
        self.assertEqual(result["nonprinting"][0]["kind"], "paragraph_mark")
        self.assertNotIn("FF00FF", result["pdf"]["colors"])

    def test_unreadable_input(self):
        self.base.write_bytes(b"")
        self.assertEqual(self.audit(2)["status"], "ERROR")
