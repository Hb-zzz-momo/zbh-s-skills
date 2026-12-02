"""Build a Markdown QA report from render and automated check manifests."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

CHECKS = {
    "montage_rhythm": "Montage 跨页节奏",
    "representative_pages": "代表页逐页检查",
    "font_and_clipping": "字体替换、遮挡与裁切",
    "contrast": "文本与图形对比度",
    "chart_readability": "图表可读性与口径",
    "connector_semantics": "箭头方向、端点与标签",
    "text_container_fit": "密集文字与容器的可见留白",
    "risk_family_coverage": "高风险版式逐类覆盖",
}


def load(path: Path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def issues(data):
    findings = []
    for key in ("issues", "placeholder_hits"):
        entries = data.get(key, [])
        if not isinstance(entries, list) or any(not isinstance(entry, dict) for entry in entries):
            raise ValueError(f"{key} must be a list of objects")
        findings.extend(entries)
    return findings


def read_issues(path: Path):
    try:
        return issues(load(path))
    except (OSError, ValueError) as error:
        return [{"severity": "BLOCKER", "message": f"无法读取检查证据 {path}: {error}"}]


def manual_review(path, source_sha):
    if not path:
        return {}, "缺人工复核记录"
    try:
        review = load(path)
    except (OSError, ValueError) as error:
        return {}, f"无法读取人工复核记录：{error}"
    reviewer = review.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip() or review.get("approved") is not True:
        return review, "缺审核人或明确批准"
    if not source_sha or review.get("pptx_sha256") != source_sha:
        return review, "人工复核与渲染使用的 PPTX 版本无法对应"
    checks = review.get("checks")
    if not isinstance(checks, dict) or any(checks.get(key) is not True for key in CHECKS):
        return review, "人工复核的必检项未全部通过"
    return review, None


def main() -> int:
    parser = argparse.ArgumentParser(description="Aggregate render, text, geometry and image QA into qa-report.md and fix-log.md.")
    for name in ("render", "text", "geometry", "images", "output", "fix_log"):
        parser.add_argument(f"--{name.replace('_', '-')}", dest=name, type=Path, required=True)
    parser.add_argument("--contract", type=Path, help="Optional Slide Contract/build bounds check JSON.")
    parser.add_argument("--manual-review", type=Path, help="Required for PASS; structured human review JSON.")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--extra", type=Path, action="append", default=[], help="Additional machine-check JSON; repeatable.")
    args = parser.parse_args()

    evidence = [args.text, args.geometry, args.images, *args.extra]
    if args.contract:
        evidence.append(args.contract)
    current = [issue for path in evidence for issue in read_issues(path)]
    previous = read_issues(args.previous) if args.previous else []
    try:
        render = load(args.render)
    except (OSError, ValueError) as error:
        render = {}
        current.append({"severity": "BLOCKER", "message": f"无法读取渲染记录：{error}"})
    source_sha = render.get("source_sha256", "")
    if not isinstance(source_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", source_sha):
        source_sha = ""

    manual, manual_problem = manual_review(args.manual_review, source_sha)
    checks = manual.get("checks")
    if not isinstance(checks, dict):
        checks = {}
    blockers = [issue for issue in current if issue.get("severity") in {"BLOCKER", "ERROR"}]
    failed_manual = any(checks.get(key) is False for key in CHECKS)
    status = "PASS"
    if blockers or failed_manual:
        status = "BLOCK"
    elif current or manual_problem or not source_sha:
        status = "CAUTION"

    lines = [
        "# PPT QA 报告",
        "",
        f"- 结论：**{status}**",
        f"- PPTX SHA-256: `{source_sha or '未核实'}`",
        f"- 渲染后端：`{render.get('backend')}`",
        f"- 页数：{render.get('slide_count')}",
        f"- 当前自动问题：{len(current)}",
        f"- 前序问题：{len(previous)}",
        "",
        "## 当前问题",
        "",
        "| 严重度 | 页 | 问题 |",
        "|---|---:|---|",
    ]
    lines += [
        f"| {i.get('severity', 'ERROR')} | {i.get('slide', i.get('slide_id', ''))} | {i.get('message', i.get('text', ''))} |"
        for i in current
    ] or ["| - | - | 无自动阻断项；仍需人工视觉检查 |"]
    lines += ["", "## 人工视觉检查", "", f"- 审核人：{manual.get('reviewer', '未填写')}"]
    if manual_problem:
        lines.append(f"- 复核缺口：{manual_problem}")
    lines += [f"- [{'x' if checks.get(k) is True else ' '}] {label}" for k, label in CHECKS.items()]
    lines += ["", "## 结论边界", "", "自动检查不能证明不存在视觉问题；人工检查未结构化完成时结论最多为 CAUTION。"]

    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    fixed = max(0, len(previous) - len(current))
    fix = [
        "# 修复记录", "", f"- 前序问题数：{len(previous)}", f"- 当前问题数：{len(current)}",
        f"- 自动推定已消除：{fixed}", "", "## 实际修复", "", "- 请填写问题、源文件修改、重新构建命令和复验结果。",
    ]
    fix_path = args.fix_log.resolve()
    fix_path.parent.mkdir(parents=True, exist_ok=True)
    fix_path.write_text("\n".join(fix) + "\n", encoding="utf-8")
    print(json.dumps({"status": status, "report": str(output), "fix_log": str(fix_path)}, ensure_ascii=False))
    return 0 if status == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
