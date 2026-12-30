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


def load_plan(path, expected=None, required_ids=None):
    raw = Path(path).read_bytes()
    digest = sha256(raw).hexdigest()
    if expected is not None:
        require(expected == digest, "goals changed: compare with the independently saved original")
    plan = parse(raw)
    fields(plan, ("goal", "assumption", "probe", "requirements"))
    for key in ("goal", "assumption", "probe"):
        text(plan[key], key)
    items = indexed(plan["requirements"])
    if required_ids is not None:
        require(isinstance(required_ids, (set, list, tuple)) and required_ids and
                all(isinstance(item, str) and item.strip() == item and item for item in required_ids),
                "supply independent requirement IDs")
        missing = set(required_ids) - items.keys()
        require(not missing, f"omitted from original plan: {sorted(missing)}")
    for name, row in items.items():
        fields(row, ("id", "source", "criterion", "file"), ("exact_text", "json_equal", "contains"))
        for key in ("source", "criterion", "file"):
            text(row[key], f"{name}.{key}")
        path = row["file"]
        require(not re.search(r"[:\\\x00]", path) and all(
            p not in ("", ".", "..") and not p.endswith((" ", ".")) for p in path.split("/")
        ), f"{name}: use a relative file path inside the evidence root")
        if "contains" in row:
            terms = row["contains"]
            require(isinstance(terms, list) and terms and all(
                isinstance(s, str) and s.strip() for s in terms
            ), f"{name}: contains needs nonempty strings")
        if "exact_text" in row:
            require(isinstance(row["exact_text"], str), f"{name}: exact_text needs a string")
    return plan, digest


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)


def verify(path, expected, evidence, root=None, *, text_reader=None, required_ids=None):
    require(isinstance(expected, str) and expected, "supply the pre-execution digest")
    plan, digest = load_plan(path, expected, required_ids)
    root = Path(root or Path(path).parent).resolve(strict=True)
    proof = parse(Path(evidence).read_bytes())
    fields(proof, ("goals_sha256", "probe_result", "results"))
    require(proof["goals_sha256"] == digest, "evidence belongs to another plan")
    text(proof["probe_result"], "probe_result")
    targets, results = indexed(plan["requirements"]), indexed(proof["results"])
    require(targets.keys() == results.keys(),
            f"unmatched IDs: {sorted(targets.keys() ^ results.keys())}")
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
        require(file not in (Path(path).resolve(), Path(evidence).resolve()), f"{name}: circular evidence")
        if file not in artifacts:
            raw = file.read_bytes()
            artifacts[file] = raw, sha256(raw).hexdigest()
        raw, actual = artifacts[file]
        require(raw or target.get("exact_text") == "", f"{name}: empty artifact")
        require(row["sha256"] == actual, f"{name}: artifact changed, repeat verification")
        if "json_equal" in target:
            require(canonical(parse(raw)) == canonical(target["json_equal"]), f"{name}: JSON mismatch")
        if "exact_text" in target:
            require(raw.decode("utf-8") == target["exact_text"], f"{name}: exact text mismatch")
        if "contains" in target:
            value = text_reader(raw, row) if text_reader else raw.decode("utf-8-sig")
            require(all(s in value for s in target["contains"]), f"{name}: required text missing")
        if target.keys() & {"json_equal", "exact_text", "contains"}:
            automatic.append(name)
    return {"status": "EVIDENCE_MATCHED", "goals_sha256": digest, "checked": list(targets),
            "independent_ids_checked": sorted(set(required_ids or [])),
            "content_checks": automatic, "record_only": sorted(targets.keys() - set(automatic)),
            "scope": "record consistency and declared checks only; review source completeness and meaning separately"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    plan = modes.add_parser("plan")
    check = modes.add_parser("verify")
    for command in (plan, check):
        command.add_argument("goals", type=Path)
        command.add_argument("--require-id", action="append", help="Required ID from independent review, repeat as needed")
    check.add_argument("--expect", required=True)
    check.add_argument("--evidence", type=Path, required=True)
    check.add_argument("--root", type=Path)
    args = parser.parse_args()
    try:
        if args.mode == "plan":
            _, digest = load_plan(args.goals, required_ids=args.require_id)
            result = {"status": "PLANNED", "goals_sha256": digest}
        else:
            result = verify(args.goals, args.expect, args.evidence, args.root, required_ids=args.require_id)
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        print(json.dumps({"status": "BLOCK", "reason": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
