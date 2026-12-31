"""Executable PPT workflow state machine with hard stage gates."""
from __future__ import annotations
import argparse
import hashlib
from io import BytesIO
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from goal_coverage import check_error, shared_checks

STAGES=("intake","evidence","narrative","slide-contract","visual-system","vertical-slice","full-build","render-qa","fix-loop","ship")
MODES=("planning-only","from-scratch","from-template","edit-existing")
REQUIRED={
 "evidence":("brief.md","material-inventory.md","missing-information.md"),
 "narrative":("sources.md","claim-evidence-map.md"),
 "slide-contract":("storyline.md",),
 "visual-system":("slide-spec.json",),
 "vertical-slice":("PRESENTATION_DESIGN.md",),
 "full-build":("slice/presentation-slice.pptx","slice/montage.png","slice/manual-review.json"),
 "render-qa":("presentation.pptx",),
 "fix-loop":("qa/pass1/qa-report.md","qa/fix-log.md"),
 "ship":("qa/pass2/qa-report.md","qa/pass2/montage.png"),
}

def state_path(project): return project/"workflow-state.json"
def load(project):
    checks = shared_checks()
    path = checks.local_file(project, "workflow-state.json")
    if not path:
        raise ValueError("missing workflow-state.json")
    state = checks.read_record(path)
    if state.get("current_stage") not in STAGES or not isinstance(state.get("history"), list):
        raise ValueError("workflow-state.json: invalid stage or history")
    return state
def save(project,state): state["updated_at"]=datetime.now(timezone.utc).isoformat(); state_path(project).write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
SLICE_CHECKS = (
    "theme_fit", "typography", "visual_motif", "information_density",
    "chart_readability", "template_feel",
)
QA_REPORT = "qa/pass2/qa-report.md"


def slide_count(pptx_bytes):
    with ZipFile(BytesIO(pptx_bytes)) as pptx:
        presentation = ET.fromstring(pptx.read("ppt/presentation.xml"))
    return len(presentation.findall("./{*}sldIdLst/{*}sldId"))


def identifiers(values):
    return isinstance(values, list) and all(
        isinstance(value, str) and bool(value) and value == value.strip() for value in values
    )


def slice_problem(project):
    try:
        review = json.loads((project / "slice/manual-review.json").read_text(encoding="utf-8"))
        slides = json.loads((project / "slide-spec.json").read_text(encoding="utf-8"))["slides"]
        slice_bytes = (project / "slice/presentation-slice.pptx").read_bytes()
        actual_count = slide_count(slice_bytes)
        slice_sha = hashlib.sha256(slice_bytes).hexdigest()
    except (ValueError, OSError, KeyError, TypeError, BadZipFile, ET.ParseError) as error:
        return f"cannot read slide specification, slice PPTX or manual review: {error}"

    if not isinstance(review, dict):
        return "manual-review.json must be an object"
    reviewer = review.get("reviewer")
    if review.get("approved") is not True or not isinstance(reviewer, str) or not reviewer.strip():
        return "explicit approval and reviewer required"
    if review.get("pptx_sha256") != slice_sha:
        return "review does not match the slice PPTX SHA-256"
    checks = review.get("checks")
    if not isinstance(checks, dict) or any(checks.get(key) is not True for key in SLICE_CHECKS):
        return "required visual checks have not all passed"
    if any(result is not True for result in checks.values()):
        return "a recorded visual check did not pass"

    if not isinstance(slides, list) or not slides or any(not isinstance(slide, dict) for slide in slides):
        return "slide-spec.json must contain the slide list"
    slide_ids = [slide.get("slide_id") for slide in slides]
    if not identifiers(slide_ids) or len(set(slide_ids)) != len(slide_ids):
        return "slide-spec.json must contain unique, non-empty slide IDs"
    families = {}
    for slide in slides:
        risk_families = slide.get("risk_families")
        if not identifiers(risk_families):
            return f"record the applicable risk families for {slide['slide_id']} (empty list if checked and none apply)"
        for family in risk_families:
            families.setdefault(family, set()).add(slide["slide_id"])
    sampled = review.get("sampled_slide_ids")
    if not identifiers(sampled) or len(set(sampled)) != len(sampled) or not set(sampled) <= set(slide_ids):
        return "sampled_slide_ids must be distinct IDs from slide-spec.json"
    if len(sampled) != actual_count or actual_count < min(3, len(slides)):
        return "sampled_slide_ids must cover every physical slide and satisfy the minimum sample size"
    representatives = review.get("risk_family_slides")
    if not isinstance(representatives, dict) or representatives.keys() != families.keys():
        return "representative slide IDs required for all declared risk families"
    for family, slide_id in representatives.items():
        if not isinstance(slide_id, str) or slide_id not in families[family] or slide_id not in sampled:
            return f"risk family {family} must map to an actual sample declared for that family"
    return None


def final_qa_problem(project, expected_files=None):
    try:
        report = (project / QA_REPORT).read_bytes()
        lines = report.decode("utf-8").splitlines()
        pptx_sha = hashlib.sha256((project / "presentation.pptx").read_bytes()).hexdigest()
    except (OSError, UnicodeError) as error:
        return f"cannot read final QA or PPTX: {error}"

    if expected_files is not None and (
        expected_files.get(QA_REPORT) != hashlib.sha256(report).hexdigest()
        or expected_files.get("presentation.pptx") != pptx_sha
    ):
        return "final QA or PPTX changed during delivery validation"
    if lines[:3] != ["# PPT QA 报告", "", "- 结论：**PASS**"]:
        return "final QA must have PASS in the canonical report header"
    if len(lines) < 4 or lines[3] != f"- PPTX SHA-256: `{pptx_sha}`":
        return "final QA must match presentation.pptx SHA-256"
    return None


def gate(project, target, state):
    missing = [p for p in REQUIRED.get(target, ()) if not (project / p).is_file()]
    digest, issue = check_error(
        project, state, intake=target == "evidence",
        contract=STAGES.index(target) >= STAGES.index("visual-system"), final=target == "ship",
    )
    if issue:
        missing.append(issue)
    elif target == "evidence":
        state["goals_sha256"] = digest
    if target == "full-build":
        issue = slice_problem(project)
        if issue:
            missing.append(f"vertical-slice: {issue}")
    if target == "ship":
        issue = final_qa_problem(project)
        if issue:
            missing.append(f"{QA_REPORT}: {issue}")
    return missing


def init(a):
    a.project.mkdir(parents=True,exist_ok=True)
    if state_path(a.project).exists(): raise SystemExit("workflow-state.json already exists")
    state={"schema_version":2,"mode":a.mode,"current_stage":"intake","history":[{"stage":"intake","result":"PASS"}]}; save(a.project,state); print(state_path(a.project)); return 0
def advance(a):
    project=a.project.resolve(); state=load(project); current=STAGES.index(state["current_stage"]); target=STAGES.index(a.to)
    if target != current+1: raise SystemExit(f"must advance one stage at a time: {state['current_stage']} -> {STAGES[current+1] if current+1<len(STAGES) else 'done'}")
    missing=gate(project,a.to,state)
    if missing: raise SystemExit(f"gate BLOCK for {a.to}; missing: "+", ".join(missing))
    state["current_stage"]=a.to; state["history"].append({"stage":a.to,"result":"PASS"}); save(project,state); print(json.dumps(state,ensure_ascii=False)); return 0
def status(a): print(json.dumps(load(a.project.resolve()),ensure_ascii=False,indent=2)); return 0
def audit(a):
    project=a.project.resolve(); state=load(project)
    if state["current_stage"] not in ("intake", "ship"):
        _, issue = check_error(project, state, contract=STAGES.index(state["current_stage"]) >= STAGES.index("visual-system"))
        if issue:
            print(json.dumps({"status":"BLOCK","reason":issue},ensure_ascii=False)); return 2
    if state["current_stage"]=="ship":
        missing=gate(project,"ship",state)
        if missing:
            state["current_stage"]="fix-loop"; state["history"].append({"stage":"ship","result":"BLOCK","reason":"; ".join(missing)}); save(project,state); print(json.dumps(state,ensure_ascii=False)); return 2
    print(json.dumps(state,ensure_ascii=False)); return 0
def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest="command",required=True)
    i=sub.add_parser("init"); i.add_argument("--project",type=Path,required=True); i.add_argument("--mode",choices=MODES,required=True); i.set_defaults(fn=init)
    a=sub.add_parser("advance"); a.add_argument("--project",type=Path,required=True); a.add_argument("--to",choices=STAGES[1:],required=True); a.set_defaults(fn=advance)
    s=sub.add_parser("status"); s.add_argument("--project",type=Path,required=True); s.set_defaults(fn=status)
    q=sub.add_parser("audit"); q.add_argument("--project",type=Path,required=True); q.set_defaults(fn=audit)
    args = p.parse_args()
    try:
        return args.fn(args)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({"status": "BLOCK", "reason": str(error)}, ensure_ascii=False))
        return 2
if __name__=="__main__": raise SystemExit(main())
