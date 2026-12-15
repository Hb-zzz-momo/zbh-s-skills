"""Validate two reply sets and emit an anonymous review packet on stdout."""
import argparse
import json
import secrets
import sys
from pathlib import Path


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate case number")
    return result


def read(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(data, dict) or not all(
        isinstance(item, str) and item.strip() for item in data.values()
    ):
        raise ValueError("expected an object of nonempty strings")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    parser.add_argument("--swap", type=int, choices=[0, 1], default=None)
    args = parser.parse_args()
    cases = read(Path(__file__).with_name("cases.json"))
    first, second = read(args.first), read(args.second)
    if not cases or cases.keys() != first.keys() or cases.keys() != second.keys():
        raise ValueError("case numbers must match cases.json exactly")
    swap = secrets.randbelow(2) if args.swap is None else args.swap
    if swap:
        first, second = second, first
    print(f"swap={swap}", file=sys.stderr)
    packet = {key: {"prompt": prompt, "A": first[key], "B": second[key]}
              for key, prompt in cases.items()}
    print(json.dumps(packet, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
