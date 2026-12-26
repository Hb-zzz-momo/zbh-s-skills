"""Check lab plans and traceable report evidence. Read-only, never execute student code."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path

CATEGORIES = ("must", "conditional", "bonus", "advice", "internal", "delivery", "external")
STYLES = ("fixed", "body", "layout")


def digest(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def example():
    """A schema illustration. Deliberately not evidence of a real meeting."""
    return {
        "lab": "<课程/实验/版本>", "report": True, "total": 2, "originals": ["题目.txt"], "revisions": ["N1"],
        "inputs": {"题目.txt": "<SHA256>", "模板.docx": "<SHA256>",
                   "格式表.md": "<SHA256>", "初议A.md": "<SHA256>", "回应A.md": "<SHA256>"},
        "agents": [{"id": "<实际agent标识，复制此项填写至少三方>", "points": "<独立判分理由>",
                    "workflow": "<先后与验证>", "initial": "初议A.md", "challenge": "<另一方ID>",
                    "reply": "<具体质询或回应>", "exchange": "回应A.md"}],
        "decision": {"points": "<分歧、依据、裁决>", "workflow": "<分歧、依据、裁决>",
                     "unresolved": [], "frozen": "2026-01-01T13:00:00+08:00"},
        "template": {"source": "模板.docx", "basis": "<课别版本、历史适配与开件证据>",
                     "style": "格式表.md", "sections": ["<按原件顺序>"],
                     "fixed": "<固定角色与格式>", "body": "<中西文字体字号、颜色、行距等>",
                     "layout": "<纸张、边距、段落、表格等>"},
        "steps": [{"id": "S1", "needs": [], "input": "<原始数据与位置>",
                   "action": "<命令或点击路径及固定参数>", "output": "<文件或可见状态>",
                   "retry": "<失败诊断与复验范围>"}],
        "points": [{"id": "P1", "kind": "must", "source": "<原件页段或用户要求>",
                    "requirement": "<一条可独立判定的要求>", "teacher": None, "internal": 2,
                    "step": "S1", "check": "<独立检查动作>", "pass": "<具体通过界限>",
                    "loss": "<不满足时扣分或阻断规则>", "evidence": "<原始文件及定位>",
                    "where": "<报告栏目或包外位置>",
                    "show": {"report": "R", "reject": "<哪种似是而非的回答应拦下>",
                             "record": "明细.csv", "columns": ["组", "行"], "observe": ["读数"],
                             "expected_key": {"组": "甲", "行": "8"},
                             "calculation": {"method": "按组计算前七行最小值并复核第八行是否首次达标",
                                             "targets": ["此前最小值", "首达行", "本行读数"],
                                             "bindings": {"此前最小值": ["甲组此前最小值为{value}"],
                                                          "首达行": ["甲组第{value}行首次达标"],
                                                          "本行读数": ["甲组本行读数为{value}"]},
                                             "inputs": ["明细.csv"], "output": "复算.json"}}}],
        "复算文件示例": {"P1": {"method": "按组计算前七行最小值并复核第八行是否首次达标",
                            "inputs": {"明细.csv": "<SHA256>"},
                            "values": {"此前最小值": "0.21", "首达行": "8", "本行读数": "0.19"}}},
        "acceptance": {"coverage": "bound", "author": "<作者 Agent ID>", "reports": {
            "R": {"docx": "成稿.docx", "pdf": "同版.pdf", "fixed_tables": [1, 2]}}},
        "报告核验": "每个在正文考核的点须有 show，结果须有 body 和读者记录。可复算量值用 calculation 冻结名称和位置，非量化点在 show.manual_reason 说明人工检查理由和动作。见 references/report-acceptance.md。",
        "说明": "无模板时 template 置空并填 feedback。未选项填 skip 理由并置 internal 为 0。条件项填 trigger。"
              "非报告实验 report 为 false。originals 列出题目，revisions 填计划修订编号，首次制作可用空数组。外部项未核实时用 ok=false 并注明 remaining。编码 UTF-8，路径相对计划目录，时间带时区。",
        "结果文件示意": {"plan_sha256": "<冻结的计划文件SHA256>", "started": "2026-01-01T13:05:00+08:00",
                      "reader_record": "首读.json",
                      "evidence": {k: "<SHA256>" for k in ("成稿.docx", "同版.pdf", "首读.json", "明细.csv",
                                                           "复算.json", "检查记录.txt", "改前.txt")},
                      "items": {"P1": {"actual": "<实测数值及定位>", "where": "<页码或附件>",
                                       "evidence": "明细.csv", "ok": True,
                                       "row": {"组": "甲", "行": "8", "读数": "0.19"},
                                       "body": {"action": {"page": 2, "quote": "<操作原句>"},
                                                "decision": {"page": 3, "quote": "<判读原句>"}}}},
                      "formats": {r: {"actual": "<源属性与渲染逐项实测>", "evidence": "检查记录.txt",
                                     "ok": True} for r in STYLES},
                      "changes": [{"id": "N1", "before_evidence": "改前.txt", "before": "<问题>", "change": "<改动>", "check": "<复验方法和界限>",
                                   "actual": "<实测及下游结果>", "evidence": "检查记录.txt", "ok": True}]}
    }


def filled(s):
    return isinstance(s, str) and s.strip().lower() not in {
        "", "tbd", "todo", "待定", "待补", "同意", "略", "完成", "通过", "正常", "无", "ok", "?", "未反馈", "待反馈", "未告知", "待确认", "未核验"} and not s.strip().startswith("<")


def number(x):
    return type(x) in (int, float) and math.isfinite(x) and x >= 0


def validate(plan, root, stage="execute", result=None, plan_sha=None):
    errors = []

    def need(ok, message):
        if not ok:
            errors.append(message)

    def fields(o, keys, label):
        for k in keys.split():
            need(filled(o.get(k)), f"{label}.{k}: missing or placeholder")

    def stamp(value, label):
        try:
            t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if t.utcoffset() is not None:
                return t
        except ValueError:
            pass
        errors.append(label + ": need timestamp with timezone")

    def files(index, label):
        need(isinstance(index, dict) and index, label + ": empty")
        for key, expected in index.items():
            p = (root / key).resolve()
            if Path(key).is_absolute() or not p.is_relative_to(root.resolve()) or not p.is_file():
                errors.append(label + ": missing or outside " + key)
            else:
                need(p.stat().st_size, label + ": empty file cannot serve as substantive evidence " + key)
                need(digest(p) == expected, label + ": hash mismatch " + key)

    def unique(records, name):
        need(isinstance(records, list) and records, name + ": empty")
        ids = [x.get("id", "") for x in records]
        need(all(x == x.strip() for x in ids), name + ": ID contains surrounding whitespace")
        need(all(filled(x) for x in ids) and len(set(ids)) == len(ids), name + ": duplicate or empty IDs")
        return ids

    fields(plan, "lab", "plan")
    need(type(plan.get("report")) is bool, "report: boolean required")
    inputs = plan.get("inputs", {})
    files(inputs, "inputs")
    originals = plan.get("originals", [])
    need(isinstance(originals, list) and originals and all(k in inputs for k in originals),
         "originals: no frozen task source")
    revisions = plan.get("revisions")
    need(isinstance(revisions, list) and len(revisions) == len(set(revisions)) and
         all(map(filled, revisions)), "revisions: need expected IDs or [] for a new task")
    agents = plan.get("agents", [])
    people = unique(agents, "agents")
    need(len(set(people)) >= 3, "agents: need three distinct participants")
    records = []
    for agent in agents:
        who = agent.get("id")
        fields(agent, "points workflow initial challenge reply exchange", str(who))
        need(agent.get("challenge") in people and agent.get("challenge") != who, f"{who}: must respond to a peer")
        for key in ("initial", "exchange"):
            doc = agent.get(key)
            need(doc in inputs, f"{who}.{key}: no frozen record")
            records.append(inputs.get(doc))
    need(len(set(records)) == len(records), "agents: duplicate initial or exchange records")
    need(not set(records).intersection(inputs.get(o) for o in originals),
         "originals: cannot use meeting minutes as assignment")
    decision = plan.get("decision", {})
    fields(decision, "points workflow", "decision")
    need(decision.get("unresolved") == [], "decision: unresolved dependency")
    frozen = stamp(decision.get("frozen"), "frozen")

    template = plan.get("template")
    if stage == "report":
        need(plan.get("report") is True, "template: report stage requires a report plan")
    if plan.get("report"):
        if not template:
            fields(plan, "feedback", "missing template")
            need(stage == "execute", "template: report blocked")
        else:
            fields(template, "source basis style " + " ".join(STYLES), "template")
            need(template.get("source") in inputs and template.get("style") in inputs
                 and inputs.get(template.get("source")) != inputs.get(template.get("style"))
                 and not {inputs.get(template.get(k)) for k in ("source", "style")}.intersection(records),
                 "template: unverified source or style")
            sections = template.get("sections", [])
            need(isinstance(sections, list) and sections and all(map(filled, sections)), "template: missing sections")

    steps = plan.get("steps", [])
    unique(steps, "steps")
    seen = set()
    for s in steps:
        k = s.get("id")
        fields(s, "input action output retry", str(k))
        deps = s.get("needs")
        need(isinstance(deps, list) and set(deps) <= seen, f"{k}: missing or out-of-order dependency")
        seen.add(k)
    points = plan.get("points", [])
    unique(points, "points")
    total, active, used, outside = 0, set(), set(), set()
    for row in points:
        rid, kind, weight = row.get("id"), row.get("kind"), row.get("internal")
        fields(row, "source requirement", str(rid))
        need(kind in CATEGORIES, f"{rid}: bad category")
        need("teacher" in row and (row["teacher"] is None or number(row["teacher"])
                                  or filled(row["teacher"])), f"{rid}: teacher points or null required")
        need(number(weight), f"{rid}: invalid internal weight")
        if number(weight):
            total += weight
        if kind == "conditional":
            fields(row, "trigger", str(rid))
        if "skip" in row:
            need(kind in {"conditional", "bonus", "advice", "internal"} and weight == 0
                 and filled(row["skip"]), f"{rid}: cannot omit this item")
            continue
        fields(row, "step check pass loss evidence where", str(rid))
        need(row.get("step") in seen, f"{rid}: unknown step")
        if kind == "external":
            need(weight == 0, f"{rid}: external status is separate from technical scores")
            outside.add(rid)
        active.add(rid)
        used.add(row.get("step"))
    need(active and seen == used, "steps: no active criteria or uncovered step")
    need(number(plan.get("total")) and math.isclose(total, plan["total"]), "internal total mismatch")

    if stage == "accept":
        r = result or {}
        need(plan_sha and r.get("plan_sha256") == plan_sha, "result: stale plan")
        start = stamp(r.get("started"), "started")
        need(start and frozen and start >= frozen, "execution predates plan")
        evidence = r.get("evidence", {})
        files(evidence, "evidence")

        def outcome(o, name, external=False):
            fields(o, "actual evidence", name)
            key = o.get("evidence")
            need(key in evidence and evidence.get(key) not in records, f"{name}: invalid result evidence")
            if external:
                need(type(o.get("ok")) is bool, f"{name}: explicitly mark external status")
                if o.get("ok") is False:
                    fields(o, "remaining", name)
            else:
                need(o.get("ok") is True, f"{name}: failed or unsupported")

        items = r.get("items", {})
        need(set(items) == active, "result: missing or unexpected criteria")
        for k, item in items.items():
            fields(item, "where", k)
            outcome(item, k, k in outside)
        if plan.get("report"):
            for role in STYLES:
                outcome(r.get("formats", {}).get(role, {}), role)
        changes = r.get("changes")
        need(isinstance(changes, list), "changes: list required, empty only if no revision")
        changed = [node.get("id") for node in changes or []]
        need(len(changed) == len(set(changed)) and set(revisions or []) <= set(changed)
             and all(map(filled, changed)) and len(changed) == r.get("revision_count", len(changed)),
             "changes: missing or duplicate revision ID")
        for n, node in enumerate(changes or []):
            old, new = node.get("before_evidence"), node.get("evidence")
            need(old in evidence and evidence.get(old) != evidence.get(new)
                 and node.get("after_evidence", new) == new, f"change{n}: need distinct before and after evidence")
            fields(node, "before change check", f"change{n}")
            outcome(node, f"change{n}")
    return errors


def main():
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("plan", type=Path, nargs="?")
    a.add_argument("--stage", choices=("execute", "report", "accept"), default="execute")
    a.add_argument("--results", type=Path)
    a.add_argument("--example", action="store_true")
    a.add_argument("--require-bindings", action="store_true",
                   help="require bound report values with an object context or table coordinates")
    a.add_argument("--require-coverage", action="store_true",
                   help="require a named report plan; block legacy and structure-only fallback")
    a.add_argument("--structure-only", action="store_true",
                   help="diagnose legacy/non-Word plans, explicitly skip report evidence checks")
    args = a.parse_args()
    if args.example:
        print(json.dumps(example(), ensure_ascii=False, indent=2))
        return 0
    if not args.plan:
        a.error("specify plan or --example")
    try:
        def check_keys(pairs):
            obj = dict(pairs)
            if len(pairs) != len(obj):
                raise ValueError("duplicate JSON key")
            return obj

        def read(p):
            return json.loads(p.read_text(encoding="utf-8-sig"), object_pairs_hook=check_keys)
        data = read(args.plan)
        result = read(args.results) if args.results else None
        root = args.plan.resolve().parent
        errors = validate(data, root, args.stage, result, digest(args.plan))
        status, details = "STRUCTURE_OK", {}
        coverage = (data.get("acceptance") or {}).get("coverage")
        if args.require_bindings and (args.structure_only or not data.get("report") or coverage != "bound"):
            errors.append("require-bindings: need a bound report plan without structure-only")
        if args.require_coverage and (args.structure_only or not data.get("report") or coverage not in ("named", "bound")):
            errors.append("require-coverage: a named report plan is required without structure-only")
        if data.get("report") and not args.structure_only and not errors:
            # A missing template can block writing without blocking the experiment.
            if args.stage != "execute" or data.get("acceptance") is not None:
                from check_report_acceptance import check_spec, check_trace
                errors += check_spec(data)
                if not errors and args.stage == "accept":
                    errors, details = check_trace(data, result, root, read)
                    status = "REPORT_TRACE_OK"
    except (AttributeError, ValueError, OSError, KeyError, TypeError, OverflowError, ImportError) as e:
        print(json.dumps({"status": "INPUT_ERROR", "error": str(e)}, ensure_ascii=False))
        return 2
    print(json.dumps({"stage": args.stage, "status": "BLOCK" if errors else status,
                      "report_trace": details or "NOT_ASSESSED", "human_review_required": True,
                      "errors": errors, "report": data.get("report"),
                      "external": [r.get("id") for r in data.get("points", []) if r.get("kind") == "external"]
                      }, ensure_ascii=False))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
