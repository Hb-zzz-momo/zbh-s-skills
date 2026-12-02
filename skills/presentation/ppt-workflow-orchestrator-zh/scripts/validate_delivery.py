"""Validate and hash a self-contained PPT delivery bundle."""
import argparse
import hashlib
import json
from pathlib import Path

from ppt_workflow import QA_REPORT, final_qa_problem, load

REQUIRED = (
    "presentation.pptx", "presentation.pdf", "brief.md", "sources.md", "claim-evidence-map.md",
    "storyline.md", "slide-spec.json", "PRESENTATION_DESIGN.md", "workflow-state.json",
    "qa/pass1/qa-report.md", "qa/fix-log.md", QA_REPORT, "qa/pass2/montage.png", "speaker-timing.json",
)
REQUIRED_DIRS = ("assets", "data", "src")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--output", type=Path, required=True)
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

    issue = final_qa_problem(root, {item["path"]: item["sha256"] for item in files})
    if issue:
        block(QA_REPORT, issue)

    result = {
        "status": "PASS" if not issues else "BLOCK",
        "root": str(root),
        "file_count": len(files),
        "issues": issues,
        "files": files,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": result["status"], "file_count": len(files), "issues": issues}, ensure_ascii=False))
    return 0 if not issues else 2


if __name__ == "__main__":
    raise SystemExit(main())
