#!/usr/bin/env python3
"""Print the base branch of an SDD main issue: `main`, or its linked epic's own
branch if the issue's `**Epic:**` line names one.

Usage:
  resolve-base-branch.py <issue-number>

Every feature is based on `main` unless its issue body's `**Epic:**` line (written
by `link-epic-feature.py`) names an epic — then its base is that epic's own
`**Branch:**` line instead (`sdd/epic-<e>-<slug>`): the single place
`sdd-flow-plan`/`sdd-flow-draft` (worktree creation), `sdd-flow-pr-validate` (the
diff range and the PR's `--base`) and the `sdd` orchestrator (Checkpoint
Plan/A's merge-base, and Independent reviews' diff rewrite) all resolve which
branch a feature's own history and PR actually target, instead of each
hardcoding `main`.

Read-only. Exits non-zero if the issue does not exist, if its body has no
`**Epic:**` line, or if a named epic's own body has no `**Branch:**` line.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

EPIC_LINE_RE = re.compile(r"^\*\*Epic:\*\*(.*)$", re.MULTILINE)
BRANCH_LINE_RE = re.compile(r"^\*\*Branch:\*\*(.*)$", re.MULTILINE)


def run_gh(args: list[str]) -> str:
    result = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"gh {' '.join(args[:2])} failed ({result.returncode})")
    return result.stdout.strip()


def _body(number: str) -> str:
    body = json.loads(run_gh(["issue", "view", number, "--json", "body"]))["body"]
    return body.replace("\r\n", "\n")


def resolve_base_branch(number: int) -> str:
    n = str(number)
    body = _body(n)
    matches = EPIC_LINE_RE.findall(body)
    if len(matches) != 1:
        raise SystemExit(f"issue #{n}: expected exactly one **Epic:** line in the body")
    epic = matches[0].strip()
    if epic in ("_none_", ""):
        return "main"
    epic_number = epic.lstrip("#")
    if not epic_number.isdigit():
        raise SystemExit(f"issue #{n}: the **Epic:** line is not '_none_' or '#<number>': {epic!r}")

    epic_body = _body(epic_number)
    branch_matches = BRANCH_LINE_RE.findall(epic_body)
    if len(branch_matches) != 1:
        raise SystemExit(f"epic #{epic_number}: expected exactly one **Branch:** line in the body")
    return branch_matches[0].strip()


def main(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 1:
        raise SystemExit("usage: resolve-base-branch.py <issue-number>")
    print(resolve_base_branch(int(argv[0])))


if __name__ == "__main__":
    main()
