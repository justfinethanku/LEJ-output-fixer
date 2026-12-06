#!/usr/bin/env python3
"""Enforce per-file source comment and line budgets."""
import argparse
import io
import json
from pathlib import Path
import re
import subprocess
import tokenize

ROOT = Path(__file__).resolve().parents[1]
PY_DIRECTIVE = re.compile(
    r"^\s*(?:noqa\b|type:\s*ignore\b|fmt:\s*(?:off|on|skip)\b|"
    r"ruff:\s*noqa\b|pylint:\s*(?:disable|enable)\b|pragma:\s*no cover\b|"
    r"mypy:|pyright:|SPDX-License-Identifier:|Copyright\b)"
)
PY_ENCODING = re.compile(r"^\s*coding[:=]\s*[-\w.]+")
SH_DIRECTIVE = re.compile(
    r"^\s*(?:shellcheck\s+disable=|SPDX-License-Identifier:|Copyright\b)"
)


def count_python_comments(source):
    count = 0
    lines = set()
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        body = token.string[1:]
        row = token.start[0]
        if (row == 1 and body.startswith("!")) or (row <= 2 and PY_ENCODING.match(body)):
            continue
        if PY_DIRECTIVE.match(body):
            continue
        count += 1
        lines.add(row)
    return count, len(lines)


def count_shell_comments(source):
    count = 0
    lines = 0
    for row, line in enumerate(source.decode("utf-8", errors="replace").splitlines(), 1):
        stripped = line.lstrip()
        if not stripped.startswith("#"):
            continue
        body = stripped[1:]
        if row == 1 and body.startswith("!"):
            continue
        if SH_DIRECTIVE.match(body):
            continue
        count += 1
        lines += 1
    return count, lines


def count_file(path):
    data = path.read_bytes()
    if path.suffix == ".py":
        return count_python_comments(data)
    if path.suffix == ".sh":
        return count_shell_comments(data)
    return None


def list_source_files(root):
    if (root / ".git").exists():
        output = subprocess.check_output(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root,
        )
        return sorted(set(output.decode("utf-8").split("\0")) - {""})
    results = []
    for path in root.rglob("*"):
        if path.is_file() and not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(root).parts):
            results.append(path.relative_to(root).as_posix())
    return sorted(results)


def parse_budget(entry):
    if isinstance(entry, int):
        return entry, entry
    if isinstance(entry, list) and len(entry) == 2:
        return int(entry[0]), int(entry[1])
    raise ValueError(f"Invalid comment ratchet entry: {entry!r}")


def check(root=ROOT, tighten=False):
    budget_path = root / ".comment-ratchet.json"
    raw = json.loads(budget_path.read_text(encoding="utf-8"))
    actual = {}
    violations = []
    for name in list_source_files(root):
        path = root / name
        if not path.is_file():
            continue
        counted = count_file(path)
        if counted is None:
            continue
        count, lines = counted
        max_count, max_lines = parse_budget(raw.get(name, [0, 0]))
        if count > max_count or lines > max_lines:
            violations.append(
                f"{name}: {count} comments / {lines} lines exceeds budget {max_count}/{max_lines}"
            )
        if count > 0:
            actual[name] = count if count == lines else [count, lines]
    if tighten and not violations:
        budget_path.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return violations


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tighten", action="store_true")
    args = parser.parse_args(argv)
    violations = check(ROOT, tighten=args.tighten)
    if violations:
        parser.exit(1, "\n".join(violations) + "\n")


if __name__ == "__main__":
    main()
