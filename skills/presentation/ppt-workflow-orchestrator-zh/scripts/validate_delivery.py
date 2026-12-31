"""Validate and hash a self-contained PPT delivery bundle."""
import argparse
import hashlib
import json
from pathlib import Path

from ppt_workflow import QA_REPORT, final_qa_problem, load
from goal_coverage import check_error

REQUIRED = (
    "goals.json", "qa/goal-evidence.json", "presentation.pptx", "presentation.pdf", "brief.md", "sources.md", "claim-evidence-map.md",
    "storyline.md", "slide-spec.json", "PRESENTATION_DESIGN.md", "workflow-state.json",
    "qa/pass1/qa-report.md", "qa/fix-log.md", QA_REPORT, "qa/pass2/montage.png", "speaker-timing.json",
)
REQUIRED_DIRS = ("assets", "data", "src")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--expect-goals", help="Original digest saved outside the authoring folder")
    parser.add_argument("--require-id", action="append", help="Required ID extracted by the reviewer")
    args = parser.parse_args()
    root = args.project.resolve()
    issues = []

    def block(path, message):
        issues.append({"severity": "BLOCKER", "message": message, "path": path})

    for rel in REQUIRED:
        f = root / rel
        if not f.is_file() or f.stat().st_size == 0:
            block(rel, "missing required file")
    for rel in REQUIRED_DIRS:
        directory = root / rel
        if not directory.is_dir() or not any(f.is_file() for f in directory.rglob("*")):
            block(rel, "missing or empty required directory")

    state = None
    try:
        state = load(root)
    except (OSError, ValueError) as error:
        block("workflow-state.json", f"cannot read workflow state: {error}")
    else:
        if not isinstance(state, dict) or state.get("current_stage") != "ship":
            block("workflow-state.json", "workflow has not reached ship")

    files = []
    output = args.output.resolve()
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.resolve() == output:
            continue
        rel = f.relative_to(root).as_posix()
        try:
            data = f.read_bytes()
        except OSError as error:
            block(rel, f"cannot read bundle file: {error}")
            continue
        files.append({"path": rel, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})

    file_hashes = {item["path"]: item["sha256"] for item in files}
    coverage = {}
    if isinstance(state, dict):
        _, error = check_error(root, state, final=True, files=file_hashes,
                               expected_goals=args.expect_goals, required_ids=args.require_id, coverage=coverage)
        if error:
            block("qa/goal-evidence.json", error)
    issue = final_qa_problem(root, file_hashes)
    if issue:
        block(QA_REPORT, issue)

    missing = coverage.get("missing_independent_ids")
    result = {
        "status": ("BLOCK" if issues else
                   "PASS" if args.expect_goals and missing == [] else "BUNDLE_ONLY"),
        "missing_independent_ids": missing,
        "scope": "Recorded checks only. Verify key facts, figures and conclusions against the originals.",
        "goal_status": "BLOCK" if issues else "EVIDENCE_MATCHED",
        "root": str(root),
        "independent_ids_supplied": args.require_id or [],
        "external_digest_supplied": args.expect_goals is not None,
        "file_count": len(files),
        "issues": issues,
        "files": files,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("status", "goal_status", "scope", "file_count",
                                            "external_digest_supplied", "missing_independent_ids",
                                            "issues")}, ensure_ascii=False))
    return 0 if not issues else 2


if __name__ == "__main__":
    raise SystemExit(main())
