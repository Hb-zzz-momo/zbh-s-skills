"""Read-only report evidence checks, called by check_lab_plan.py.

A trace is not a grade. Never execute student code, use a network service or
infer that a quotation explains an operation. The independent reader does that.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEXT_TAGS = {W + "t", "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"}


def compact(s):
    return "".join(s.split())


def raw_value(value):
    # A real key or column may itself be called "正常", "无", or "通过".
    return isinstance(value, str) and bool(value.strip())


def meaningful(value):
    return isinstance(value, str) and compact(value).lower() not in {
        "", "pass", "ok", "true", "tbd", "todo", "通过", "同意", "正常", "已核验", "完成", "无", "略", "待补",
        "未核验", "未知", "未核实", "待确认", "待核实", "待定", "待反馈", "未确认", "不清楚", "已通过", "?", "未反馈"
    } and not value.lstrip().startswith("<")


def csv_row(path, show, row):
    """Check uniqueness over the entire key domain and the cited observation."""
    keys, values = show["columns"], show["observe"]
    if set(row) != set(keys + values) or not all(isinstance(v, str) and v.strip() for v in row.values()):
        return "provide the frozen key and value columns as nonempty strings"
    if any(row[k] != v for k, v in show.get("expected_key", {}).items()):
        return "CSV row belongs to a different object than the frozen task"
    with path.open(encoding="utf-8-sig", newline="") as f:
        data = csv.DictReader(f)
        fields = data.fieldnames or []
        if len(fields) != len(set(fields)) or not set(row) <= set(fields):
            return "ambiguous or missing CSV column"
        match, seen = None, set()
        for actual in data:
            if None in actual or any(v is None for v in actual.values()):
                return "malformed CSV record"
            key = tuple(actual[k] for k in keys)
            if not all(v.strip() for v in key):
                return "missing CSV key"
            if key in seen:
                return "duplicate CSV key"
            seen.add(key)
            if all(actual[k] == row[k] for k in keys):
                match = actual
    if match is None or any(match.get(k) != row[k] for k in values):
        return "no matching CSV observation"


# A comma separating short values is not a thousands separator. Treat
# exponents, fractions and percentage signs as part of the numeric token.
_DECIMAL = r"(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?|\.\d+"
_SCALAR = rf"[+-]?(?:{_DECIMAL})(?:[eE][+-]?\d+)?"
_NUMBER = re.compile(rf"{_SCALAR}(?:/{_SCALAR})?[%‰]?")
_SIGNS = str.maketrans("−－＋％", "--+%")


def numeric_text(value):
    # Keep a spaced comma as a separator even before a three-digit value.
    return compact(re.sub(r",\s+(?=\d{3}(?!\d))", "，", value)).translate(_SIGNS)


def contains_value(text, literal, interior):
    # A literal can include units, words or an entire equation. Neither
    # boundary may split a number, even if an earlier match did so.
    return any(m.start() not in interior and m.end() not in interior
               for m in re.finditer(re.escape(literal), text))


def number_interior(text):
    return {i for m in _NUMBER.finditer(text) for i in range(m.start() + 1, m.end())}


def valid_bindings(bindings, targets):
    """Prose has explicit alternatives. Rectangular tables have a row key and column."""
    if not isinstance(bindings, dict) or set(bindings) != set(targets):
        return False
    for loc in bindings.values():
        if isinstance(loc, list):
            if not loc or any(
                not isinstance(q, str) or q.count("{value}") != 1
                or not any(c.isalpha() for c in q.replace("{value}", ""))
                or "{" in q.replace("{value}", "") or "}" in q.replace("{value}", "")
                for q in loc
            ):
                return False
            continue
        if not isinstance(loc, dict) or set(loc) != {"row", "column"}:
            return False
        row, col = loc["row"], loc["column"]
        if (not isinstance(row, dict) or not raw_value(col)
                or not all(raw_value(k) and raw_value(v) for k, v in row.items())
                or len(set(map(compact, [col, *row]))) != len(row) + 1):
            return False
    return True


def word_rectangles(tables):
    """Unmerged text cells only. Never read a containing form as its nested table."""
    for table in tables:
        if any(next(table.iter(W + tag), None) is not None
               for tag in ("gridSpan", "vMerge", "hMerge", "gridBefore", "gridAfter")):
            continue
        if any(c.tag == W + "tbl" for c in table.iter() if c is not table):
            continue
        rows = [[compact("".join(el.text or "" for el in cell.iter() if el.tag in TEXT_TAGS))
                 for cell in tr.findall(W + "tc")] for tr in table.findall(W + "tr")]
        if (len(rows) >= 2 and rows[0] and all(rows[0]) and len(set(rows[0])) == len(rows[0])
                and all(len(r) == len(rows[0]) for r in rows)):
            yield rows


def pdf_lines(path):
    """Preserve word boxes and vertical rules at each baseline, in PDF points."""
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    with pymupdf.open(str(path)) as pdf:
        for page in pdf:
            lines, rules, horizontal = [], [], []
            for obj in page.get_drawings():
                stroke, fill = obj.get("color"), obj.get("fill")
                black_stroke = stroke and not any(stroke) and obj.get("stroke_opacity", 1)
                black_fill = fill and not any(fill) and obj.get("fill_opacity", 1)
                if not (black_stroke or black_fill):
                    continue
                for item in obj["items"]:
                    if item[0] == "l":
                        a, b = item[1:3]
                        if abs(a.x - b.x) < 1 and abs(a.y - b.y) > 3:
                            rules.append((a.x, min(a.y, b.y), max(a.y, b.y)))
                        if abs(a.y - b.y) < 1 and abs(a.x - b.x) > 0:
                            horizontal.append((a.y, min(a.x, b.x), max(a.x, b.x)))
                    elif item[0] == "re":
                        rect = item[1]
                        if black_stroke and rect.width >= 3 and rect.height >= 3:
                            # A cell may be one outlined rectangle, not four line items.
                            rules.extend((x, rect.y0, rect.y1) for x in (rect.x0, rect.x1))
                            horizontal.extend((y, rect.x0, rect.x1) for y in (rect.y0, rect.y1))
                        if rect.width < 3 < rect.height:
                            rules.append(((rect.x0 + rect.x1)/2, rect.y0, rect.y1))
                        if rect.height < 3 and rect.width > 0:
                            horizontal.append(((rect.y0 + rect.y1)/2, rect.x0, rect.x1))
            for x0, y0, x1, y1, text, *_ in sorted(
                    page.get_text("words"), key=lambda b: ((b[1] + b[3]) / 2, b[0])):
                mid = (y0 + y1) / 2
                if not lines or mid - lines[-1][0] > 3:
                    lines.append((mid, []))
                lines[-1][1].append((x0, x1, compact(text)))
            yield [(sorted(row), sorted({x for x, a, b in rules if a < mid < b}), mid, horizontal)
                   for mid, row in lines]


def cell_boxes(line, cells):
    """One or more words per cell. A word cannot straddle two cells."""
    words = line[0]
    pos, boxes = 0, []
    for cell in cells:
        text, start = "", pos
        while pos < len(words) and len(text) < len(cell):
            text += words[pos][2]
            pos += 1
        if not text or text != cell:
            return None
        boxes.append((words[start][0], words[pos-1][1]))
    return boxes if pos == len(words) else None


def within_grid(boxes, rules):
    """A complete grid must contain every glyph in its respective cell."""
    n = len(boxes)
    if len(rules) < n + 1:
        return not any(a < x < b for a, b in boxes for x in rules)
    return any(all(rules[j+i] < a <= b < rules[j+i+1] for i, (a, b) in enumerate(boxes))
               for j in range(len(rules)-n))


def aligned(head, boxes, rules):
    """Use real separators if present. Otherwise check the header centres."""
    if not boxes or not within_grid(head, rules) or not within_grid(boxes, rules):
        return False
    for i, (left, right) in enumerate(zip(head, head[1:])):
        if left[1] >= right[0] or boxes[i][1] >= boxes[i+1][0]:
            return False
        dividers = [x for x in rules if left[1] < x < right[0]]
        if dividers:
            if not (boxes[i][1] < min(dividers) and max(dividers) < boxes[i+1][0]):
                return False
        elif not sum(boxes[i]) < (sum(left) + sum(right)) / 2 < sum(boxes[i+1]):
            return False
    return True


def continuous_rule(segments, lo, hi):
    """Word commonly emits a separate rectangle at every column boundary."""
    groups = {}
    for y, a, b in segments:
        groups.setdefault(round(y, 1), []).append((a, b))
    for group in groups.values():
        pos = lo
        for left, right in sorted(group):
            if left > pos + 0.7:
                break
            pos = max(pos, right)
        if pos >= hi:
            return True
    return False


def middle_rule(head, pages):
    """Check the line below a uniquely located multi-column text header."""
    starts = [(page, j, cell_boxes(line, head)) for page in pages
              for j, line in enumerate(page) if cell_boxes(line, head)]
    if len(starts) != 1:
        return False
    page, j, boxes = starts[0]
    if j + 1 >= len(page):
        return False
    low, high = page[j][2], page[j+1][2]
    spans = [rule for rule in page[j][3] if low < rule[0] < high]
    return continuous_rule(spans, boxes[0][0], boxes[-1][1])


def active_borders(element):
    return {edge.tag.removeprefix(W) for edge in (() if element is None else element)
            if edge.get(W + "val") not in (None, "nil", "none") and edge.get(W + "sz") != "0"}


def has_three_rules(rows):
    # The separator can be the header's bottom or the first data row's top.
    sides = [[active_borders(c.find(W + "tcPr/" + W + "tcBorders"))
              for c in tr.findall(W + "tc")] for tr in rows]
    if len(sides) < 2 or not all(sides) or any(any(row) for row in sides[2:]):
        return False
    return ((all(v == {"bottom"} for v in sides[0]) and not any(sides[1]))
            or (not any(sides[0]) and all(v == {"top"} for v in sides[1])))


def quoted_numbers(raw, templates):
    """Match complete tokens. Preserve spaces when distinguishing m from mm."""
    text = numeric_text(raw)
    parts = [numeric_text(t).split("{value}") for t in templates]
    offsets = [i for i, c in enumerate(raw) if not c.isspace()]
    for m in _NUMBER.finditer(text):
        matches = [right for left, right in parts if text.endswith(left, 0, m.start())]
        valid = [s for s in matches if text.startswith(s, m.end())]
        if valid:
            if extends_unit(raw, text, m.end() + len(max(valid, key=len)), offsets):
                yield None
            else:
                yield m.group()
        elif any(len(left) > 1 and left[-1] in "为是取得=＝:：" and right
                 and text.endswith(left, 0, m.start()) for left, right in parts):
            # An explicit subject followed by another reading with a missing
            # or substituted unit needs review, even if a prior claim matched.
            yield None


def extends_unit(raw, text, end, offsets):
    if not (0 < end < len(text) and text[end-1].isalnum()):
        return False
    if text[end] in "/／∕⁄·⋅×^⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹每":
        return True
    return (text[end-1:end+1].isascii() and text[end-1:end+1].isalpha()
            and offsets[end-1] + 1 == offsets[end])


def quotation_matches(raw, quote):
    text = numeric_text(raw)
    interior = number_interior(text)
    offsets = [i for i, c in enumerate(raw) if not c.isspace()]
    return any(m.start() not in interior and m.end() not in interior
               and not extends_unit(raw, text, m.end(), offsets)
               for m in re.finditer(re.escape(quote), text))


def invalid_table_tail(tables):
    # A cell ending directly with a nested table can parse as XML but fail in Word.
    return any(len(cell) and cell[-1].tag == W + "tbl" for t in tables
               for tr in t.findall(W + "tr") for cell in tr.findall(W + "tc"))


def cell_problem(location, value, rectangles, lines, quote):
    filters = {compact(k): compact(v) for k, v in location["row"].items()}
    col = compact(location["column"])
    candidates = []
    for table in rectangles:
        head = table[0]
        if col not in head or not filters.keys() <= set(head):
            continue
        for i, row in enumerate(table[1:], 1):
            if all(row[head.index(k)] == v for k, v in filters.items()):
                candidates.append((table, i, row[head.index(col)]))
    if len(candidates) != 1:
        return "ambiguous or missing Word table row or column"
    table, i, cell = candidates[0]
    if numeric_text(cell) != numeric_text(value):
        return "wrong value at the frozen Word row and column"
    if "".join(table[i]) not in compact(quote):
        return "quotation omits the identified table row"
    # Only a contiguous header and data prefix on the same page qualify.
    # Refuse ambiguous, split, or wrapped tables for manual inspection.
    starts = [(j, cell_boxes(line, table[0])) for j, line in enumerate(lines)
              if cell_boxes(line, table[0])]
    if len(starts) != 1 or starts[0][0] + i >= len(lines):
        return "missing or ambiguous PDF table on the cited page"
    start, head = starts[0]
    if not within_grid(head, lines[start][1]):
        return "PDF table column positions conflict with the visible header grid"
    for k in range(1, i + 1):
        line = lines[start+k]
        if not aligned(head, cell_boxes(line, table[k]), line[1]):
            return "PDF table cells or column positions differ from Word, or need manual inspection"


def bound_problem(bindings, values, body, original, rendered, rectangles, lines):
    """Require the value under each name in its own predeclared context."""
    claims = body.get("claims", {})
    if not isinstance(claims, dict) or not claims.keys() <= bindings.keys():
        return "unexpected or invalid per-target quotation"
    citations = [body["decision"], *claims.values()]
    if any(not isinstance(c, dict) or not meaningful(c.get("quote")) for c in citations):
        return "invalid or missing numerical quotation"
    for label, placement in bindings.items():
        evidence = claims.get(label, body["decision"])
        if not isinstance(evidence, dict):
            return f"{label}: invalid evidence"
        num, raw = evidence.get("page"), evidence.get("quote")
        if type(num) is not int or not 1 <= num <= len(rendered) or not meaningful(raw):
            return f"{label}: missing page or quotation"
        target = numeric_text(values[label])
        if not _NUMBER.fullmatch(target) or any(c.isspace() for c in values[label].strip()):
            return f"{label}: need one numeric token, with units in the context or header"
        if compact(raw) not in compact(original) or compact(raw) not in compact(rendered[num-1]):
            return f"{label}: quotation missing in Word or PDF"
        if isinstance(placement, dict):
            problem = cell_problem(placement, target, rectangles, lines[num-1], raw)
            if problem:
                return f"{label}: {problem}"
            continue
        quote = numeric_text(raw)
        seen = list(quoted_numbers(raw, placement))
        if target not in seen:
            return f"{label}: value not attached to the frozen object or unit"
        if any(v != target for c in citations
               for v in quoted_numbers(c["quote"], placement)):
            return f"{label}: conflicting readings or units in decision and cited evidence"
        for text in (original, rendered[num-1]):
            if not quotation_matches(text, quote):
                return f"{label}: quotation changes or truncates a number or unit in Word or PDF"


def check_calculation(proof, key, decision, evidence, root, read_json, sources=(), binding_sources=None):
    """Match a separately recomputed result to its inputs and the quoted claim."""
    filename = proof["output"]
    if filename not in evidence:
        return "missing recomputation output"
    row = read_json(root / filename).get(key, {})
    if row.get("method") != proof.get("method"):
        return "recomputation method differs from the frozen task"
    inputs = row.get("inputs", {})
    if set(inputs) != set(proof["inputs"]) or any(
            not digest or digest != evidence.get(path) for path, digest in inputs.items()):
        return "recomputation inputs are missing or stale"
    values = row.get("values")
    if "targets" in proof:
        actual = set(values) if isinstance(values, dict) else set()
        expected = set(proof["targets"])
        if actual != expected:
            return ("recomputation target set differs from the frozen task"
                    f" (missing={sorted(expected-actual)}, unexpected={sorted(actual-expected)})")
        if "bindings" in proof:
            if not all(raw_value(v) for v in values.values()) or binding_sources is None:
                return "missing bound values or document context"
            return bound_problem(proof["bindings"], values, *binding_sources)
        values = list(values.values())
    if (not isinstance(values, list) or not values
            or not all(raw_value(v) and re.search(r"\d", v) for v in values)):
        return "missing recomputed values"
    text = numeric_text(decision)
    interior = number_interior(text)
    for value in values:
        if not contains_value(text, numeric_text(value), interior):
            return "decision is missing a recomputed value or its units"
    # Check the quote in context as well. Otherwise "234" would count as
    # evidence when the only actual occurrence is the end of "1,234".
    for raw in sources:
        source = numeric_text(raw)
        if not contains_value(source, text, number_interior(source)):
            return "decision changes or truncates a number in Word or PDF"


def word(path, *, raw=False):
    with ZipFile(path) as z:
        doc = ET.fromstring(z.read("word/document.xml"))
    body = doc.find(W + "body")
    # Formatting runs can split a unit (e.g. mm). A new paragraph cannot
    # silently extend the last word on the previous line into a longer unit.
    text = "".join("\n" if n.tag == W + "p" else n.text or ""
                   for n in body.iter() if n.tag in TEXT_TAGS or n.tag == W + "p").lstrip("\n")
    return (text if raw else compact(text)), list(body.iter(W + "tbl"))


def table_signature(t):
    """Compare the source table properties, not edited text or nested tables."""
    def tree(node):
        if node is None:
            return None
        return node.tag, sorted(node.attrib.items()), [tree(child) for child in node]
    cells = []
    for row in t.findall(W + "tr"):
        props = (cell.find(W + "tcPr") for cell in row.findall(W + "tc"))
        cells.append([tree(p) for p in props])
    return tree(t.find(W + "tblPr")), tree(t.find(W + "tblGrid")), cells


def is_template_table(candidate, source):
    if table_signature(candidate) != table_signature(source):
        return False
    # A grid alone is not an identity. Original labels and their direct colors
    # must survive in the same cells. Exclude descendants of nested tables.
    def cells(tbl):
        for row in tbl.findall(W + "tr"):
            for cell in row.findall(W + "tc"):
                yield cell

    def glyphs(cell):
        for r in (z for z in in_table(cell) if z.tag == W + "r"):
            color = r.find(W + "rPr/" + W + "color")
            attrs = sorted(color.attrib.items()) if color is not None else []
            for txt in r.findall(W + "t"):
                for ch in compact(txt.text or ""):
                    yield ch, attrs

    for old, new in zip(cells(source), cells(candidate)):
        fixed = list(glyphs(old))
        # In a fill-in cell only a trailing blank line is replaceable.
        end = len(fixed)
        while end and fixed[end - 1][0] in "_＿":
            end -= 1
        if len(fixed) - end >= 2:
            fixed = fixed[:end]
        if fixed and list(glyphs(new))[:len(fixed)] != fixed:
            return False
    return True


def in_table(t):
    for child in t:
        if child.tag != W + "tbl":
            yield child
            yield from in_table(child)


def check_added(t):
    """Direct Word properties only. Unknown/inherited formatting needs review."""
    issues = Counter()
    edges = t.find(W + "tblPr/" + W + "tblBorders")
    active = active_borders(edges)
    rows = t.findall(W + "tr")
    first = rows[0] if rows else None
    grid = {"top", "bottom"} <= active and active & {"left", "start"} and active & {"right", "end"}
    if not grid:
        if active != {"top", "bottom"} or len(rows) < 2:
            issues["missing outer border"] += 1
        elif not has_three_rules(rows):
            issues["incomplete or extra three-line table rule"] += 1
    if first is None:
        issues["missing header row"] += 1
    else:
        head = first.findall(W + "tc")
        if not head or any(not any(n.tag in TEXT_TAGS and (n.text or "").strip()
                                   for n in in_table(cell)) for cell in head):
            issues["empty header cell"] += 1
        for r in in_table(first):
            if r.tag == W + "r" and any((q.text or "").strip() for q in r.findall(W + "t")):
                b = r.find(W + "rPr/" + W + "b")
                if b is None or b.get(W + "val") in {"0", "false", "off"}:
                    issues["unresolved header bold"] += 1
    for el in in_table(t):
        kind = el.tag.removeprefix(W)
        attrs = {key.removeprefix(W): val for key, val in el.attrib.items()}
        theme = any(key.startswith("theme") for key in attrs)
        if kind in ("tblBorders", "tcBorders", "pBdr"):
            for edge in el:
                if edge.get(W + "val") in ("nil", "none"):
                    continue
                color = edge.get(W + "color", "inherited").upper()
                if color != "000000" or edge.get(W + "themeColor"):
                    issues["border " + color] += 1
        elif kind == "shd":
            fill = attrs.get("fill", "auto").upper()
            if fill not in ("FFFFFF", "AUTO") or attrs.get("val") not in (None, "clear", "nil") or theme:
                issues["shading " + fill] += 1
        elif kind == "highlight" and attrs.get("val") != "none":
            issues["highlight"] += 1
        elif kind == "tblStyle":
            issues["unresolved table style"] += 1
        elif kind == "r" and el.find(W + "t") is not None:
            c = el.find(W + "rPr/" + W + "color")
            if c is None or c.get(W + "val", "").upper() != "000000" or c.get(W + "themeColor"):
                issues["colored or unresolved text"] += 1
    return dict(issues)


def pages(path):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    with pymupdf.open(str(path)) as pdf:
        return [p.get_text() for p in pdf]


def criteria(plan):
    return [p for p in plan["points"] if "skip" not in p and p["kind"] not in ("external", "delivery")]


def check_spec(plan):
    """Fail before writing a report if the test cannot distinguish common mistakes."""
    errors = []
    spec = plan.get("acceptance") or {}
    reports = spec.get("reports", {})
    if not isinstance(reports, dict) or not reports:
        return ["acceptance.reports: freeze document paths and per-point probes first"]
    if spec.get("author") not in {a["id"] for a in plan["agents"]}:
        errors.append("acceptance.author: identify the author on the planning team")
    if "coverage" in spec and spec["coverage"] not in ("named", "bound"):
        errors.append("acceptance.coverage: use bound, named or omit for legacy diagnostics")
    bound = spec.get("coverage") == "bound"
    named = bound or spec.get("coverage") == "named"
    targets = set()
    for key, doc in reports.items():
        fixed = doc.get("fixed_tables")
        if not isinstance(fixed, list) or not all(type(n) is int and n > 0 for n in fixed) or len(set(fixed)) != len(fixed):
            errors.append(key + ": fixed_tables must map template tables to distinct 1-based positions")
        for ext in ("docx", "pdf"):
            path = doc.get(ext, "")
            if (not meaningful(key) or Path(path).suffix.lower() != "." + ext or path in targets
                    or Path(path).anchor or ".." in Path(path).parts):
                errors.append(key + ": unique final ." + ext + " path required")
            targets.add(path)
    used = set()
    for p in criteria(plan):
        key, link = p["id"], p.get("show", {})
        rid, record = link.get("report"), link.get("record")
        if (rid not in reports or not meaningful(record) or record in targets or record in plan["originals"]
                or Path(record).anchor or ".." in Path(record).parts):
            errors.append(key + ": name the target report and separate primary record")
        used.add(rid)
        if not meaningful(link.get("reject")) or link["reject"] in (p["check"], p["pass"]):
            errors.append(key + ": missing a counterexample to the reading task")
        if named and "calculation" not in link and not meaningful(link.get("manual_reason")):
            errors.append(key + ": specify the expected measurements or explain manual verification")
        if "calculation" in link:
            proof = link["calculation"]
            if "manual_reason" in link:
                errors.append(key + ": a calculation cannot be marked as manual")
            if named or "targets" in proof:
                labels = proof.get("targets")
                if (not isinstance(labels, list) or not labels or not all(map(meaningful, labels))
                        or len({compact(v).casefold() for v in labels}) != len(labels)):
                    errors.append(key + ": freeze distinct measurement names before verification")
            if "bindings" in proof and not bound:
                errors.append(key + ": cannot downgrade bindings to legacy or named coverage")
            if bound and (not isinstance(labels, list) or not all(map(raw_value, labels))
                          or not valid_bindings(proof.get("bindings"), labels)):
                errors.append(key + ": freeze a local context or row and column for each result")
            sources, output = proof.get("inputs"), proof.get("output")
            if (not isinstance(sources, list) or not all(raw_value(k) for k in sources)
                    or record not in sources or len(sources) != len(set(sources))
                    or not meaningful(proof.get("method")) or not raw_value(output)
                    or Path(output).suffix.lower() != ".json" or output in sources
                    or any(Path(k).anchor or ".." in Path(k).parts or k in targets
                           for k in sources + [output])):
                errors.append(key + ": freeze recomputation method, primary inputs and a separate JSON result")
        if str(record).lower().endswith(".csv"):
            a, b = link.get("columns"), link.get("observe")
            if not all(isinstance(v, list) and v and all(map(raw_value, v)) for v in (a, b)) or len(set(a+b)) != len(a+b):
                errors.append(key + ": specify disjoint CSV key columns and observed columns")
            else:
                expected = link.get("expected_key", {})
                if not isinstance(expected, dict) or not set(expected) <= set(a) or not all(map(raw_value, expected.values())):
                    errors.append(key + ": expected_key must be a subset of the frozen key with string values")
                elif set(expected) != set(a) and not meaningful(link.get("key_rule")):
                    errors.append(key + ": bind known key values and explain how to compute remaining keys")
    if used != set(reports):
        errors.append("acceptance: every report needs at least one reading task")
    return errors


def check_trace(plan, result, root, read_json):
    """Call only after the plan and result file indexes pass structural validation."""
    errors, details = [], {}
    spec, evidence = plan["acceptance"], result["evidence"]
    receipt = result.get("reader_record")
    if receipt not in evidence:
        errors.append("reader_record: missing hashed, independent readback")
        record = {}
    else:
        record = read_json(root / receipt)
    reader = record.get("reader", "")
    if not meaningful(reader) or reader.strip().casefold() == spec["author"].strip().casefold():
        errors.append("reader: must be independent of the author")
    readings = record.get("reports", {})
    if set(readings) != set(spec["reports"]):
        errors.append("reader_record: report set mismatch")
    try:
        _, template = word(root / plan["template"]["source"])
    except (OSError, BadZipFile, ET.ParseError, KeyError):
        return errors + ["template: cannot inspect DOCX, compare the original manually"], details

    for rid, doc in spec["reports"].items():
        pdf, docx = doc["pdf"], doc["docx"]
        if pdf not in evidence or docx not in evidence:
            errors.append(rid + ": unverified Word/PDF pair")
            continue
        try:
            original, tables = word(root / docx, raw=True)
            body = compact(original)
            rendered = pages(root / pdf)
        except (ImportError, OSError, RuntimeError, ValueError, BadZipFile, ET.ParseError, KeyError) as exc:
            errors.append(f"{rid}: cannot inspect the DOCX or PDF ({exc})")
            continue
        fixed = doc["fixed_tables"]
        if len(fixed) != len(template) or any(n > len(tables) or not is_template_table(tables[n-1], t)
                                               for n, t in zip(fixed, template)):
            errors.append(rid + ": template table mapping or properties changed")
        findings = {}
        for i, t in enumerate(tables, 1):
            if i not in fixed:
                issues = check_added(t)
                if issues:
                    findings[str(i)] = issues
                    errors.append(f"{rid}: added table {i} requires format review {issues}")
        details[rid] = dict(pages=len(rendered), added_tables=len(tables)-len(fixed), table_issues=findings)
        note = readings.get(rid, {})
        if any(note.get(kind + "_sha256") != evidence[doc[kind]] for kind in ("docx", "pdf")):
            errors.append(rid + ": readback is missing or identifies another document version")
        checks = [p for p in criteria(plan) if p["show"]["report"] == rid]
        # Inventory only. Missing or failed checks must never imply a full review.
        details[rid]["value_checks_requested"] = [p["id"] for p in checks if "calculation" in p["show"]]
        details[rid]["no_value_check"] = [p["id"] for p in checks if "calculation" not in p["show"]]
        details[rid]["named_targets"] = {p["id"]: p["show"]["calculation"]["targets"] for p in checks
                                        if "targets" in p["show"].get("calculation", {})}
        details[rid]["manual_review"] = {p["id"]: p["show"]["manual_reason"] for p in checks
                                         if "manual_reason" in p["show"]}
        bound = spec.get("coverage") == "bound"
        rectangles, lines = [], []
        if bound:
            if invalid_table_tail(tables):
                errors.append(rid + ": add the missing paragraph after a nested Word table")
            details[rid]["value_bindings"] = {p["id"]: p["show"]["calculation"]["bindings"]
                                               for p in checks if "calculation" in p["show"]}
            simple = [t for i, t in enumerate(tables, 1) if i not in fixed
                      and active_borders(t.find(W + "tblPr/" + W + "tblBorders")) == {"top", "bottom"}]
            if simple or any(isinstance(slot, dict) for mapping in details[rid]["value_bindings"].values()
                             for slot in mapping.values()):
                rectangles = list(word_rectangles(tables))
                lines = list(pdf_lines(root / pdf))
                for t in simple:
                    for table in word_rectangles([t]):
                        if len(table[0]) > 1 and not middle_rule(table[0], lines):
                            errors.append(rid + ": check the three-line table header separator in the PDF")
        responses = note.get("findings", {})
        if set(responses) != {p["id"] for p in checks}:
            errors.append(rid + ": independent reading tasks incomplete")
        for p in checks:
            k, link = p["id"], p["show"]
            item = result["items"][k]
            source = item["evidence"]
            if source != link["record"] or evidence[source] in (evidence[docx], evidence[pdf], evidence.get(receipt)):
                errors.append(k + ": primary record does not match the frozen task")
            elif source.lower().endswith(".csv"):
                try:
                    problem = csv_row(root / source, link, item.get("row", {}))
                except (UnicodeError, csv.Error) as exc:
                    problem = str(exc)
                if problem:
                    errors.append(f"{k}: {problem}")
            response = responses.get(k, {})
            pos = response.get("page")
            if (response.get("verdict") != "supported" or not meaningful(response.get("answer"))
                    or type(pos) is not int or not 1 <= pos <= len(rendered)):
                errors.append(k + ": independent reader reports gap, unknown or missing evidence")
            quotes = []
            for role in ("action", "decision"):
                citation = item.get("body", {}).get(role, {})
                num, raw = citation.get("page"), citation.get("quote")
                if not meaningful(raw) or type(num) is not int or not 1 <= num <= len(rendered):
                    errors.append(f"{k}.{role}: specify an actual report page and quotation")
                    continue
                q = compact(raw)
                if q not in compact(rendered[num-1]) or q not in body:
                    errors.append(f"{k}.{role}: quotation not found on page {num} and in Word")
                if q in quotes:
                    errors.append(k + ": distinguish the operation from its result or decision")
                quotes.append(q)
                if role == "decision" and "calculation" in link:
                    problem = check_calculation(link["calculation"], k, raw, evidence, root, read_json,
                                                (original, rendered[num-1]),
                                                (item["body"], original, rendered, rectangles, lines))
                    if problem:
                        errors.append(f"{k}: {problem}")
    return errors, details
