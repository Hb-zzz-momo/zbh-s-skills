"""Check a source-derived plan and current evidence, without running supplied code."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key: {key}")
        result[key] = value
    return result


def parse(raw):
    def reject(value):
        raise ValueError(f"invalid JSON number: {value}")

    return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys, parse_constant=reject)


def read_record(path, raw=None):
    """Keep the failed input identifiable, especially when it was inherited."""
    try:
        obj = parse(Path(path).read_bytes() if raw is None else raw)
        require(isinstance(obj, dict), "expected a JSON object")
        return obj
    except (ValueError, RecursionError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def text(value, field):
    require(isinstance(value, str) and value.strip().casefold() not in {
        "", "-", "...", "n/a", "tbd", "todo", "ok", "pass", "unknown", "未测", "待定", "通过", "无",
    }, f"missing or placeholder {field}")


def fields(row, required, optional=()):
    require(isinstance(row, dict), "expected a JSON object")
    require(set(required) <= row.keys(), f"missing fields: {sorted(set(required) - row.keys())}")
    extra = row.keys() - set(required) - set(optional)
    require(not extra, f"unknown fields: {sorted(extra)}")


def indexed(rows):
    require(isinstance(rows, list) and rows, "nonempty item list required")
    result = {}
    for row in rows:
        identifier = row.get("id") if isinstance(row, dict) else None
        require(isinstance(identifier, str) and identifier.strip(), "nonempty ID required")
        require(identifier == identifier.strip() and identifier not in result, f"invalid/duplicate id: {identifier}")
        result[identifier] = row
    return result


def relative_file(row, name):
    path = row["file"]
    text(path, f"{name}.file")
    require(not re.search(r"[:\\\x00]", path) and all(
        p not in ("", ".", "..") and not p.endswith((" ", ".")) for p in path.split("/")
    ), f"{name}: use a relative file path inside the evidence root")
    return path


def validate_start(start, items):
    fields(start, ("before", "sample"))
    used = {row["file"] for row in items.values()}
    for stage in ("before", "sample"):
        rows = indexed(start[stage])
        require(rows.keys() <= items.keys(), f"{stage}: reference original requirement IDs")
        files = set()
        for name, row in rows.items():
            fields(row, ("id", "file"), ("json_equal", "json_fields", "exact_text"))
            path = relative_file(row, name)
            require(path not in used, f"{stage}: separate route, sample and delivery files")
            files.add(path)
            require(len(row) == 3, f"{stage}.{name}: specify one observable check")
            if "json_fields" in row:
                wanted = row["json_fields"]
                require(isinstance(wanted, dict) and wanted and all(k.strip() for k in wanted),
                        f"{name}: nonempty JSON fields required")
            expected = row.get("exact_text", row.get("json_equal", row.get("json_fields")))
            require(expected is not None, f"{name}: missing observation")
            if "exact_text" in row or isinstance(expected, str):
                text(expected, f"{stage}.{name}")
            if isinstance(expected, dict):
                verdicts = {"ok", "pass", "passed", "status", "success", "verdict", "通过", "状态"}
                require({k.strip().casefold() for k in expected} - verdicts,
                        f"{name}: a verdict alone is not an observation")
        used.update(files)


def local_file(folder, name):
    """Resolve only fixed names inside the selected task, never an ancestor or a path from JSON."""
    root = Path(folder).resolve(strict=True)
    path = root
    for part in Path(name).parts:
        require(part not in (".", "..") and not Path(part).anchor, "expected a fixed relative name")
        path = path / part
        try:
            path.lstat()
        except FileNotFoundError:
            return None
        require(path.resolve(strict=True) == path, f"{name}: expected a local task file")
    require(path.is_file(), f"{name}: expected a local task file")
    return path


def task_plan(path):
    path = Path(path)
    if path.is_dir():
        path = local_file(path, "goals.json")
        require(path, "missing goals.json in the selected task")
    return path


def intake_pin(folder, expected=None, name="intake.json"):
    """Only the saved digest can pin a continuation. Never derive it from the new plan."""
    path = local_file(folder, name)
    if not path:
        return expected, None
    record = read_record(path)
    if "status" in record:
        require(record["status"] == "PLANNED", f"{name}: expected the original plan, not a later verdict")
    saved = record.get("goals_sha256", record.get("goals"))
    require(isinstance(saved, str) and re.fullmatch("[0-9a-f]{64}", saved),
            f"{name}: missing or invalid original goals digest")
    require(record.get("goals", saved) == saved and (expected is None or saved == expected),
            f"{name}: conflicting goals digest; recover the original handoff")
    scope = record.get("scope")
    if "scope" in record:
        require(isinstance(scope, list) and scope and
                all(isinstance(i, str) and i.strip() == i and i for i in scope) and
                len(scope) == len(set(scope)), f"{name}: invalid original scope")
    return saved, scope


def load_plan(path, expected=None, required_ids=None, *, pinned=False):
    path = task_plan(path)
    expected, scope = intake_pin(path.parent, expected)
    require(not pinned or expected, "supply the saved plan digest or restore intake.json")
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if expected is not None:
        require(expected == digest, "goals changed: compare with the independently saved original")
    plan = read_record(path, raw)
    fields(plan, ("goal", "assumption", "probe", "requirements"), ("start",))
    for key in ("goal", "assumption", "probe"):
        text(plan[key], key)
    items = indexed(plan["requirements"])
    if scope is not None:
        require(set(scope) == items.keys(),
                f"intake.json: unmatched original IDs: {sorted(set(scope) ^ items.keys())}")
    if required_ids is not None:
        require(isinstance(required_ids, (set, list, tuple)) and required_ids and
                all(isinstance(item, str) and item.strip() == item and item for item in required_ids),
                "supply independent requirement IDs")
        missing = set(required_ids) - items.keys()
        require(not missing, f"omitted from original plan: {sorted(missing)}")
    for name, row in items.items():
        fields(row, ("id", "source", "criterion", "file"), ("exact_text", "json_equal", "contains"))
        for key in ("source", "criterion"):
            text(row[key], f"{name}.{key}")
        relative_file(row, name)
        if "contains" in row:
            terms = row["contains"]
            require(isinstance(terms, list) and terms and all(
                isinstance(s, str) and s.strip() for s in terms
            ), f"{name}: contains needs nonempty strings")
        if "exact_text" in row:
            require(isinstance(row["exact_text"], str), f"{name}: exact_text needs a string")
    if "start" in plan:
        validate_start(plan["start"], items)
    return plan, digest


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def compare_content(name, target, raw):
    if "json_equal" in target:
        require(canonical(parse(raw)) == canonical(target["json_equal"]), f"{name}: JSON mismatch")
    if "json_fields" in target:
        observed = parse(raw)
        require(isinstance(observed, dict), f"{name}: expected a JSON object")
        for key, wanted in target["json_fields"].items():
            require(key in observed and canonical(observed[key]) == canonical(wanted),
                    f"{name}: JSON field mismatch: {key}")
    if "exact_text" in target:
        require(raw.decode("utf-8") == target["exact_text"], f"{name}: exact text mismatch")


def original_files(goals):
    # A matching word in a requirement ID is not evidence of actual execution.
    plan = Path(goals).resolve(strict=True)
    receipt = local_file(Path(goals).parent, "intake.json")
    return {plan, receipt} if receipt else {plan}


def reused(file, blocked):
    return file in blocked or any(other.is_file() and file.samefile(other) for other in blocked)


def _early_files(plan, goals, digest, stage, before=None, *, final=False, exclude=()):
    """Read existing local observations. Never run commands supplied in a plan."""
    require("start" in plan, "no start checks in this plan")
    require(stage in ("before", "sample"), "expected before or sample")
    require(stage == "sample" or before is None, "before stage does not take a previous result")
    base = Path(goals).resolve(strict=True).parent
    blocked = original_files(goals) | set(exclude)
    result = {"goals_sha256": digest}
    for phase in ("before", "sample"):
        snapshots = {}
        # A changed route must not silently pick up an old trial of the same name.
        folder = base if phase == "before" else base / digest
        require(folder.resolve() == folder, f"{phase}: expected a dedicated evidence directory")
        for row in plan["start"][phase]:
            name = f"{phase}.{row['id']}"
            file = (folder / row["file"]).resolve()
            require(file.is_relative_to(folder) and file.is_file() and not reused(file, blocked),
                    f"{name}: missing, invalid or reused evidence path: {file}")
            if file not in snapshots:
                snapshots[file] = file.read_bytes()
            compare_content(name, row, snapshots[file])
        blocked.update(snapshots)
        # Also bind fields that were not asserted, e.g. the selected runtime or template.
        hashes = {p.relative_to(base).as_posix(): sha256(raw).hexdigest() for p, raw in snapshots.items()}
        digest = sha256(canonical([digest, phase, hashes]).encode()).hexdigest()
        result[phase + "_sha256"] = digest
        if phase == stage:
            return dict(result, status=phase.upper() + "_MATCHED")
        if not final:
            require(before == digest, "missing or changed before evidence; repeat the preflight")


def checkpoint(path, expected, stage, *, before=None, required_ids=None):
    path = task_plan(path)
    plan, digest = load_plan(path, expected, required_ids, pinned=True)
    return _early_files(plan, path, digest, stage, before)


def verify(path, expected, evidence, root=None, *, text_reader=None, required_ids=None):
    path = task_plan(path)
    plan, digest = load_plan(path, expected, required_ids, pinned=True)
    root = Path(root or Path(path).parent).resolve(strict=True)
    protected = original_files(path)
    proof_path = Path(evidence).resolve(strict=True)
    require(not reused(proof_path, protected), "circular evidence: expected a separate result record")
    protected.add(proof_path)
    proof = read_record(proof_path)
    required = ("goals_sha256", "probe_result", "results")
    fields(proof, required + (("sample_sha256",) if "start" in plan else ()))
    require(proof["goals_sha256"] == digest, "evidence belongs to another plan")
    text(proof["probe_result"], "probe_result")
    targets, results = indexed(plan["requirements"]), indexed(proof["results"])
    require(targets.keys() == results.keys(),
            f"unmatched IDs: {sorted(targets.keys() ^ results.keys())}")
    if "start" in plan:
        exclude = {Path(evidence).resolve(), *((root / row["file"]).resolve() for row in targets.values())}
        early = _early_files(plan, path, digest, "sample", final=True, exclude=exclude)
        require(proof["sample_sha256"] == early["sample_sha256"],
                "sample evidence changed; repeat the affected checks")
    # Multiple checks of one file must observe the same bytes.
    artifacts = {}
    automatic = []
    for name, target in targets.items():
        row = results[name]
        fields(row, ("id", "location", "observed", "status", "sha256"))
        require(row["status"] == "PASS", f"{name}: unresolved result")
        require(isinstance(row["location"], str) and row["location"].strip(), f"{name}: missing location")
        text(row["observed"], f"{name}.observed")
        file = (root / target["file"]).resolve(strict=True)
        require(file.is_relative_to(root) and file.is_file(), f"{name}: invalid evidence path")
        require(not reused(file, protected), f"{name}: circular evidence: {file.name}")
        if file not in artifacts:
            raw = file.read_bytes()
            artifacts[file] = raw, sha256(raw).hexdigest()
        raw, actual = artifacts[file]
        require(raw or target.get("exact_text") == "", f"{name}: empty artifact")
        require(row["sha256"] == actual, f"{name}: artifact changed, repeat verification")
        compare_content(name, target, raw)
        if "contains" in target:
            value = text_reader(raw, row) if text_reader else raw.decode("utf-8-sig")
            require(all(s in value for s in target["contains"]), f"{name}: required text missing")
        if target.keys() & {"json_equal", "exact_text", "contains"}:
            automatic.append(name)
    return {"status": "EVIDENCE_MATCHED", "goals_sha256": digest, "checked": list(targets),
            "independent_ids_checked": sorted(set(required_ids or [])),
            "missing_independent_ids": sorted(targets.keys() - set(required_ids or [])),
            "content_checks": automatic, "record_only": sorted(targets.keys() - set(automatic)),
            "scope": "record consistency and declared checks only; review source completeness and meaning separately"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    plan = modes.add_parser("plan")
    before = modes.add_parser("before", help="Check the actual proposed route before any affected action")
    sample = modes.add_parser("sample", help="Check a bounded trial before scaling")
    check = modes.add_parser("verify")
    for command in (plan, before, sample):
        command.add_argument("goals", type=Path)
    check.add_argument("goals", type=Path, nargs="?", help="Defaults to the evidence directory")
    for command in (plan, before, sample, check):
        command.add_argument("--require-id", action="append", help="Required ID from independent review, repeat as needed")
    for command in (before, sample, check):
        command.add_argument("--expect", help="Original digest if not inherited from intake.json")
    sample.add_argument("--before", required=True, help="before_sha256 retained at preflight")
    check.add_argument("--evidence", type=Path, required=True)
    check.add_argument("--root", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "plan":
            original, digest = load_plan(args.goals, required_ids=args.require_id)
            result = {"status": "PLANNED", "goals_sha256": digest,
                      "scope": [r["id"] for r in original["requirements"]]}
        elif args.mode in ("before", "sample"):
            result = checkpoint(args.goals, args.expect, args.mode,
                                before=getattr(args, "before", None), required_ids=args.require_id)
        else:
            result = verify(args.goals or args.evidence.parent, args.expect, args.evidence,
                            args.root, required_ids=args.require_id)
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        print(json.dumps({"status": "BLOCK", "reason": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
