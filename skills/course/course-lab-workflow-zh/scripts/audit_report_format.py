"""Read-only DOCX and native PDF format diagnostics. Never decides template compliance."""
import argparse
from collections import defaultdict
import hashlib
import io
import json
import posixpath
import re
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

NS = {
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def compact(text):
    return "".join(text.split())


def attrs(node):
    return {} if node is None else {k.split("}")[-1]: v for k, v in node.items()}


def image_info(z, shape, targets):
    """Compare visible source rectangle to displayed extent. Never resolve external links."""
    from PIL import Image

    info = {"kind": shape.tag.split("}")[-1], "ok": None, "expected": None}
    try:
        blips = shape.findall(".//a:blip", NS)
        if len(blips) != 1 or shape.find(".//a:tile", NS) is not None:
            raise ValueError("not one stretched bitmap")
        rid = blips[0].attrib["{%s}embed" % NS["r"]]
        info["ref"] = rid
        name = posixpath.normpath(posixpath.join("word", targets[rid])).lstrip("/")
        if not name.startswith("word/media/"):
            raise ValueError("unknown target")
        with Image.open(io.BytesIO(z.read(name))) as im:
            if im.getexif().get(274, 1) != 1:
                raise ValueError("EXIF orientation")
            width, height = im.size
        if any(int(a.get("rot", 0)) for a in shape.findall(".//a:xfrm", NS)):
            raise ValueError("rotation")
        if attrs(shape.find(".//a:fillRect", NS)):
            raise ValueError("non-default fill rectangle")
        rect = attrs(shape.find(".//a:srcRect", NS))
        l, t, r, b = (int(rect.get(k, 0)) for k in "ltrb")
        extent = attrs(shape.find("wp:extent", NS))
        cx, cy = int(extent["cx"]), int(extent["cy"])
        if min(l, t, r, b) < 0 or max(l+r, t+b) >= 100000 or min(cx, cy) <= 0:
            raise ValueError("invalid crop or extent")
        expected = width * (100000-l-r) / (height * (100000-t-b))
        info.update(cropped=bool(l or t or r or b), expected=round(expected, 7),
                    displayed=round(cx/cy, 7), ok=abs(cx/cy/expected-1) <= 0.02)
    except (KeyError, OSError, ValueError, Image.DecompressionBombError) as exc:
        info["reason"] = type(exc).__name__
    return info


def read_word(raw):
    paragraphs, texts, images, decorations, nonprinting = [], [], [], [], []
    text_tags = {"{%s}t" % NS[key] for key in ("w", "m")}
    run_tags = {"{%s}r" % NS[key] for key in ("w", "m")}
    with ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(z.read("word/document.xml"))
        path = "word/_rels/document.xml.rels"
        rels = ET.fromstring(z.read(path)) if path in z.namelist() else []
        targets = {r.get("Id"): r.get("Target", "") for r in rels if r.get("TargetMode") != "External"}
        for shape in root.iter():
            if shape.tag in ("{%s}inline" % NS["wp"], "{%s}anchor" % NS["wp"]):
                images.append(image_info(z, shape, targets))
            elif shape.tag in ("{urn:schemas-microsoft-com:vml}imagedata",
                               "{urn:schemas-microsoft-com:vml}image"):
                images.append({"kind": "VML", "ok": None, "expected": None})
            elif shape.tag in ("{%s}highlight" % NS["w"], "{%s}shd" % NS["w"]):
                style = attrs(shape)
                if style.get("val") not in ("nil", "none") and style not in decorations:
                    decorations.append(style)
        for n, p in enumerate(root.iter("{%s}p" % NS["w"]), 1):
            # Word may interleave ordinary text with inline or displayed OMML.
            text = compact("".join(t.text or "" for t in p.iter() if t.tag in text_tags))
            for elem in p:
                if elem.tag == "{%s}pPr" % NS["w"]:
                    kind = "paragraph_mark"
                elif elem.tag == "{%s}r" % NS["w"] and not any(
                        compact(t.text or "") for t in elem.findall("w:t", NS)):
                    kind = "empty_run"
                else:
                    continue
                color = attrs(elem.find("w:rPr/w:color", NS))
                if color:
                    nonprinting.append(dict(p=n, kind=kind, color=color,
                                            fonts=attrs(elem.find("w:rPr/w:rFonts", NS))))
            if not text:
                continue
            def prop(tag):
                return attrs(p.find("w:pPr/w:" + tag, NS))
            texts.append((n, text, p.find("w:pPr/w:numPr", NS) is not None))
            runs = []
            for run in p.iter():
                if run.tag not in run_tags or not any(compact(t.text or "") for t in run if t.tag in text_tags):
                    continue
                style = {k: attrs(run.find("w:rPr/w:" + k, NS))
                         for k in ("rStyle", "rFonts", "sz", "b", "i", "u", "color")}
                style = {k: v for k, v in style.items() if v or run.find("w:rPr/w:" + k, NS) is not None}
                if style not in runs:
                    runs.append(style)
            paragraphs.append(dict(p=n, style=prop("pStyle"), spacing=prop("spacing"),
                                   indent=prop("ind"), align=prop("jc"), direct=runs))
    return paragraphs, texts, images, decorations, nonprinting


def script_pairs(raw):
    """Look for a directly formatted Word script detached from its literal base."""
    with ZipFile(io.BytesIO(raw)) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
    pairs = set()
    for p in doc.findall(".//w:p", NS):
        prev = ""
        for r in p.findall(".//w:r", NS):
            value = compact("".join(t.text or "" for t in r.findall("w:t", NS)))
            align = attrs(r.find("w:rPr/w:vertAlign", NS)).get("val")
            if value and prev and align in ("superscript", "subscript"):
                pairs.add((prev[-8:], value[:8]))
            if value:
                prev = value
    return pairs


def read_pdf(raw, scripts=()):
    import pymupdf

    colors, fonts, vectors = defaultdict(str), defaultdict(set), defaultdict(set)
    text, leading_scripts, previous = [], [], ""
    with pymupdf.open(stream=raw, filetype="pdf") as pdf:
        for i, page in enumerate(pdf, 1):
            text.append(compact(page.get_text()))
            for block in page.get_text("dict", flags=0)["blocks"]:
                for line in block.get("lines", []):
                    # Compact text equality alone misses a detached unit exponent.
                    # A separate math span or PDF text object is only a review cue.
                    first = "".join(s["text"] for s in line["spans"]).lstrip()
                    if not first:
                        continue
                    if (first[0] in "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻₀₁₂₃₄₅₆₇₈₉₊₋"
                            or any(previous.endswith(a) and compact(first).startswith(b) for a, b in scripts)):
                        leading_scripts.append(dict(page=i, xy=[round(v, 1) for v in line["bbox"][:2]]))
                    previous = compact(first)
                    for s in line["spans"]:
                        value = compact(s["text"])
                        if value:
                            colors["%06X" % s["color"]] += value
                            fonts["%s %.2fpt" % (s["font"], s["size"])].add(i)
            for drawing in page.get_drawings():
                for kind in ("fill", "color"):
                    rgb = drawing.get(kind)
                    if rgb is not None:
                        key = "".join("%02X" % round(x*255) for x in rgb)
                        if key not in ("000000", "FFFFFF"):
                            vectors[kind + ":" + key].add(i)
    info = dict(pages=len(text), leading_scripts=leading_scripts, colors={k: len(v) for k, v in colors.items()},
                fonts={k: sorted(v) for k, v in fonts.items()},
                vectors={k: sorted(v) for k, v in vectors.items()})
    return info, colors, "".join(text)


def pair_flags(paragraphs, text):
    """Order-sensitive diagnostic. Unmatched fields, running headers etc. require review."""
    errors = []
    for n, value, numbered in paragraphs:
        pos = text.find(value)
        if pos < 0:
            errors.append(n)
            continue
        if pos and not (numbered and re.fullmatch(r"[（(]?[一二三四五六七八九十\d]+[.）、)]", text[:pos])):
            errors.append(n)
        text = text[pos+len(value):]
    return errors + (["trailing"] if text else [])


def check_roles(rules, paragraphs):
    """Only verify direct properties declared by the caller. Inherited values need confirmation."""
    if not isinstance(rules, dict) or not rules:
        raise ValueError("empty role rules")
    index = {p["p"]: p for p in paragraphs}
    errors = {}
    for role, rule in rules.items():
        numbers = rule.get("p") if isinstance(rule, dict) else None
        if not isinstance(numbers, list) or not numbers or len(rule) < 2 or any(
                type(n) is not int or n < 1 for n in numbers):
            raise ValueError("each role needs positive paragraph indices and properties")
        attrs_to_check = {k: v for k, v in rule.items() if k != "p"}
        allowed = {"spacing", "indent", "align", "rFonts", "sz", "color", "b", "i", "u"}
        if any(k not in allowed or not isinstance(v, dict) or not v for k, v in attrs_to_check.items()):
            raise ValueError("each property must be a supported, nonempty attribute map")
        for n in numbers:
            item = index.get(n)
            bad = []
            if item is None:
                bad.append("missing")
            else:
                for prop, wanted in attrs_to_check.items():
                    rows = [item] if prop in {"spacing", "indent", "align"} else item["direct"]
                    if not rows or any(row.get(prop, {}).get(k) != str(v)
                                       for row in rows for k, v in wanted.items()):
                        bad.append(prop)
            if bad:
                errors.setdefault(role, {})[n] = bad
    return errors


def audit(args):
    from pathlib import Path

    raw = Path(args.docx).read_bytes()
    paragraphs, texts, images, decor, nonprinting = read_word(raw)
    if args.images_only:
        return {"images": images}
    base, output = Path(args.template_pdf).read_bytes(), Path(args.pdf).read_bytes()
    template, fixed, source = read_pdf(base)
    report, used, text = read_pdf(output, script_pairs(raw))
    flags = {}
    roles = {}
    if report["leading_scripts"]:
        flags["line_initial_script"] = report["leading_scripts"]
    if args.rules:
        rules = json.loads(Path(args.rules).read_text(encoding="utf-8-sig"))
        mismatches = check_roles(rules, paragraphs)
        roles = {k: len(set(v["p"])) for k, v in rules.items()}
        if mismatches:
            flags["role"] = mismatches
    # A paragraph mark controls future typing and may have its own template color.
    # Inventory it separately, without counting it as visible PDF text.
    empty = [i["p"] for i in nonprinting if i["kind"] == "empty_run" and
             i["color"].get("val") not in {"000000", *fixed}]
    if empty:
        flags["empty_run_color"] = empty
    if not source or not text or not texts:
        flags["text_unavailable"] = True
    # Compare the actual colored strings. A matching palette alone misses added blue answers.
    changes = {k: [len(fixed[k]), len(used[k])] for k in sorted(set(used) | set(fixed))
               if k != "000000" and fixed[k] != used[k]}
    if changes:
        flags["text_color"] = changes
    vectors = sorted(set(template["vectors"]) ^ set(report["vectors"]))
    if vectors:
        flags["vector_color"] = vectors
    if decor:
        flags["xml_decoration"] = decor
    pairs = pair_flags(texts, text)
    if pairs:
        flags["text_pair"] = pairs
    problems = [i for i, x in enumerate(images, 1) if x["ok"] is not True]
    if problems:
        flags["image"] = problems
    hashes = {k: hashlib.sha256(v).hexdigest()
              for k, v in (("docx", raw), ("pdf", output), ("template_pdf", base))}
    return dict(status="REVIEW" if flags else "NO_AUTOMATIC_FLAGS", flags=flags,
                sha256=hashes, roles=roles, nonprinting=nonprinting, template=template, pdf=report, paragraphs=paragraphs, images=images,
                manual_checks=["native export provenance and version", "template roles and fixed text",
                               "equation layout, fractions, scripts and reading order",
                               "inherited styles, fonts, spacing, colors, empty runs, paragraph marks and numbering",
                               "all pages, headers, footers, tables, screenshots and print readability"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docx", required=True)
    parser.add_argument("--pdf")
    parser.add_argument("--rules", help="optional role-specific direct OOXML properties, JSON")
    parser.add_argument("--template-pdf")
    parser.add_argument("--images-only", action="store_true", help="geometry data for Word helpers")
    args = parser.parse_args()
    if not args.images_only and not (args.pdf and args.template_pdf):
        parser.error("provide --pdf and --template-pdf for a format audit")
    try:
        data = audit(args)
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "reason": type(exc).__name__, "detail": str(exc)}))
        return 2
    print(json.dumps(data, indent=2))
    return int(data.get("status") == "REVIEW")


if __name__ == "__main__":
    sys.exit(main())
