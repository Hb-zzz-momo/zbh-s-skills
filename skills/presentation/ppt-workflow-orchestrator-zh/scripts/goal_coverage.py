"""Compare a planned and delivered deck with the original task, not its own page count."""
from __future__ import annotations

from hashlib import sha256
import importlib.util
from io import BytesIO
from pathlib import Path
import posixpath
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from validate_contract import validate


def shared_checks():
    script = Path(__file__).resolve().parents[3] / "guardrail/skill-readiness-zh/scripts/goal_check.py"
    spec = importlib.util.spec_from_file_location("goal_check", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def visible_paragraphs(node):
    # A hidden group suppresses its descendants, not its visible siblings.
    props = node.find("./*/{*}cNvPr")
    if props is not None and props.get("hidden", "0").lower() in ("1", "true", "on"):
        return
    if node.tag.endswith("}p"):
        yield "".join(t.text or "" for t in node.iterfind(".//{*}t"))
        return
    for child in node:
        yield from visible_paragraphs(child)


def slide_texts(raw):
    """Read only slides in the presentation order, not notes or orphaned parts."""
    with ZipFile(BytesIO(raw)) as package:
        def xml(name):
            if not name.startswith("ppt/") or package.getinfo(name).file_size > 32 * 1024 * 1024:
                raise ValueError("invalid or oversized slide XML")
            return ET.fromstring(package.read(name))

        deck = xml("ppt/presentation.xml")
        rels = {rel.get("Id"): rel.get("Target")
                for rel in xml("ppt/_rels/presentation.xml.rels")
                if rel.get("Type", "").endswith("/slide") and rel.get("TargetMode") != "External"}
        out = []
        for entry in deck.findall("./{*}sldIdLst/{*}sldId"):
            rel_id = next((v for k, v in entry.attrib.items() if k.endswith("}id")), None)
            name = posixpath.normpath(posixpath.join("ppt", rels[rel_id])).lstrip("/")
            slide = xml(name)
            if not slide.tag.endswith("}sld"):
                raise ValueError("invalid slide relationship")
            if slide.get("show", "1").lower() in ("0", "false", "off"):
                out.append(None)
                continue
            shapes = slide.find("./{*}cSld/{*}spTree")
            if shapes is None:
                raise ValueError("missing slide shape tree")
            out.append("\n".join(visible_paragraphs(shapes)))
        return out


def project_plan(project, checks, *, expected=None, required_ids=None, goals=None,
                 standalone=False, intake=False):
    """One source of project constraints for direct, stage and package checks."""
    local = checks.local_file(project, "goals.json")
    if standalone:
        state = checks.local_file(project, "workflow-state.json")
        if state:
            workflow = checks.read_record(state)
            saved = workflow.get("goals_sha256")
            if not saved and workflow.get("current_stage") != "intake":
                raise ValueError("workflow-state.json: missing goals digest; recover the original intake")
            if saved and expected is not None and expected != saved:
                raise ValueError("workflow-state.json: conflicting goals digest; check original intake")
            expected = saved or expected
        expected, scope = checks.intake_pin(project, expected)
    else:
        scope = None

    expected, audit_scope = checks.intake_pin(project, expected, "qa/intake.json")
    criteria = checks.local_file(project, "qa/independent-criteria.json")
    if not local and not goals:
        if standalone and expected is None and not criteria:
            return None, None
        raise ValueError("missing goals.json; restore the original checklist")
    plan, digest = checks.load_plan(goals or local, expected, required_ids, pinned=not intake)
    if goals and local and checks.task_plan(goals).resolve() != local:
        # An explicit copy may be outside the working folder, but must match the local version too.
        checks.load_plan(local, digest)
    ids = {r["id"] for r in plan["requirements"]}
    for original in (scope, audit_scope):
        if original and set(original) != ids:
            raise ValueError(f"unmatched intake IDs: {sorted(set(original) ^ ids)}")
    if criteria:
        independent = checks.read_record(criteria).get("ids")
        if not isinstance(independent, list) or not independent or not all(
                isinstance(i, str) and i.strip() == i and i for i in independent) or len(set(independent)) != len(independent):
            raise ValueError("invalid independent-criteria.json IDs")
        if set(independent) - ids:
            raise ValueError(f"omitted from original plan: {sorted(set(independent) - ids)}")
    return plan, digest


def check_project(project, state, *, intake=False, contract=False, final=False, files=None,
                  expected_goals=None, required_ids=None, coverage=None):
    """Return the locked digest. Raise on missing, stale or inconsistent evidence."""
    checks = shared_checks()
    goals = project / "goals.json"
    expected = None if intake else state.get("goals_sha256")
    if not intake and not expected:
        raise ValueError("no original goals digest; recover the intake record or start a reviewed copy")
    if expected_goals is not None and expected_goals != expected:
        raise ValueError("workflow differs from the original handoff digest")
    plan, digest = project_plan(project, checks, expected=expected, required_ids=required_ids,
                                intake=intake)
    requirements = {r["id"]: r for r in plan["requirements"]}
    planning = state.get("mode") == "planning-only"
    artifact = "slide-spec.json" if planning else "presentation.pptx"
    for item in requirements.values():
        if item["file"] != artifact or (not planning and item.keys() & {"json_equal", "exact_text"}):
            raise ValueError(f"each deck requirement must refer to {artifact} with supported checks")
    if not (contract or final):
        return digest

    spec = checks.read_record(project / "slide-spec.json")
    issues = validate(spec, goal_ids=set(requirements))
    if issues:
        raise ValueError(str(issues[:3]))
    if not final:
        return digest
    if planning:
        raise ValueError("planning-only cannot certify a delivered deck")
    proof = project / "qa/goal-evidence.json"
    raw = (project / artifact).read_bytes()
    texts = slide_texts(raw)
    if len(texts) != len(spec["slides"]):
        raise ValueError("actual slide count differs from the contract")
    slides = {s["slide_id"]: (s, value) for s, value in zip(spec["slides"], texts)}

    def locate(row):
        refs = row["location"].split(",")
        selected = []
        for ref in refs:
            slide, value = slides[ref.strip()]
            if value is None or row["id"] not in slide.get("goal_ids", []):
                raise ValueError(f"{row['id']}: unmapped or hidden slide {ref}")
            selected.append(value)
        return "\n".join(selected)

    checks.verify(goals, digest, proof, project, text_reader=lambda _, row: locate(row))
    for row in checks.read_record(proof)["results"]:
        locate(row)
        if row["sha256"] != sha256(raw).hexdigest():
            raise ValueError("PPTX changed during evidence verification")
    if files is not None:
        protected = ["workflow-state.json", "goals.json", "slide-spec.json", artifact, "qa/goal-evidence.json"]
        for rel in ("intake.json", "qa/intake.json", "qa/independent-criteria.json"):
            if rel in files or (project / rel).exists():
                protected.append(rel)
        for rel in protected:
            if files.get(rel) != sha256((project / rel).read_bytes()).hexdigest():
                raise ValueError(f"changed during delivery validation: {rel}")
    if coverage is not None:
        coverage["missing_independent_ids"] = sorted(requirements.keys() - set(required_ids or []))
    return digest


def check_error(project, state, **kwargs):
    try:
        return check_project(project, state, **kwargs), None
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError, RuntimeError,
            BadZipFile, ET.ParseError) as error:
        return None, f"goals: {error}"
