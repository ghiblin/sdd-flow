#!/usr/bin/env python3
"""Scaffold the repo's constitution.md if it doesn't exist yet, and flag it if it has
grown past a size most agents stop reliably following.

Usage:
  scaffold-constitution.py <repo-root> [--template <path>] [--max-lines 200]

Idempotent: never overwrites an existing constitution.md. Prints exactly one line:
  created constitution.md
  present constitution.md
  present constitution.md -- WARN: <n> lines, over the <max> recommended; move
  repeatable rules into a CI check instead of this file

Exit 0 either way. The size warning is a signal for a human to act on (split the
file, move a rule into CI), not a hard gate the way sdd_gate_guard.py's build-gate
check is -- a constitution's content is a judgement call this script cannot make.
"""
from __future__ import annotations

import argparse
from pathlib import Path

DEFAULT_MAX_LINES = 200
DEFAULT_TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "constitution.md"


def scaffold(repo_root: Path, template: Path, max_lines: int) -> str:
    target = repo_root / "constitution.md"
    if not target.exists():
        target.write_text(template.read_text(encoding="utf-8"), encoding="utf-8")
        return "created constitution.md"
    line_count = len(target.read_text(encoding="utf-8").splitlines())
    if line_count > max_lines:
        return (
            f"present constitution.md -- WARN: {line_count} lines, over the "
            f"{max_lines} recommended; move repeatable rules into a CI check "
            "instead of this file"
        )
    return "present constitution.md"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--max-lines", type=int, default=DEFAULT_MAX_LINES)
    args = parser.parse_args(argv)
    print(scaffold(args.repo_root, args.template, args.max_lines))


if __name__ == "__main__":
    main()
