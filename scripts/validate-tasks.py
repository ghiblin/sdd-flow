#!/usr/bin/env python3
"""Check that an SDD main issue's Task Map (if any) is fully done before its stage advances.

Usage:
  validate-tasks.py <issue-number> [--repo .]

No `## Task Map` section → prints "no task map" and exits 0: every feature that never
triggered `sdd-flow-plan`'s size/split gate passes trivially. Otherwise, for every task:
it must be checked `[x]`; its `sub-issue:` field must resolve to a CLOSED GitHub issue
(checked independently of the checkbox, in case of drift); and if its `branch` is
`dedicated:<name>`, that branch must be an ancestor of the feature branch tip — `git
merge-base --is-ancestor <name> <feature-branch>`, run in `--repo` (default the current
directory). `sdd-flow-tdd` merges a dedicated branch back with `git merge --no-ff`, never
squash/rebase, exactly so this ancestor check stays reliable. The feature branch name
comes from the issue's own `**Branch:**` line, the same convention `sdd_route.py` uses.
Exits 0 only when every task passes; otherwise exits 1, printing each blocking task.
Stdlib only; importable (`validate`, `main`).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_map  # noqa: E402

BRANCH_PREFIX = "**Branch:**"


def run_gh(args: list[str]) -> str:
    """Run `gh` with UTF-8 stdout; exit non-zero on failure."""
    result = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"gh {' '.join(args[:2])} failed ({result.returncode})")
    return result.stdout.strip()


def run_git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8"
    )


def read_body(number: str) -> str:
    return task_map.normalize(json.loads(run_gh(["issue", "view", number, "--json", "body"]))["body"])


def feature_branch(number: str, body: str) -> str:
    lines = [ln for ln in body.split("\n") if ln.startswith(BRANCH_PREFIX)]
    if len(lines) != 1:
        raise SystemExit(f"issue #{number}: expected exactly one '{BRANCH_PREFIX}' line in the body")
    branch = lines[0][len(BRANCH_PREFIX):].strip()
    if not re.fullmatch(rf"sdd/{re.escape(number)}-[\w.-]+", branch):
        raise SystemExit(f"issue #{number}: the '{BRANCH_PREFIX}' line is not sdd/{number}-<slug>")
    return branch


def sub_issue_closed(ref: str) -> bool:
    num = ref.lstrip("#")
    state = json.loads(run_gh(["issue", "view", num, "--json", "state"]))["state"]
    return state == "CLOSED"


def merged(repo: Path, branch: str, into: str) -> bool:
    return run_git(repo, "merge-base", "--is-ancestor", branch, into).returncode == 0


def validate(number: int, repo: Path | str = ".") -> tuple[bool, list[str], bool]:
    """Return (ok, problems, has_task_map). `problems` is empty whenever `ok` is true."""
    n = str(number)
    repo = Path(repo)
    body = read_body(n)
    tasks = task_map.parse_tasks(n, body)
    if not tasks:
        return True, [], False
    branch = feature_branch(n, body)
    problems = []
    for task in tasks:
        if not task.done:
            problems.append(f"{task.id} ({task.title}): not checked off yet")
            continue
        if task.sub_issue is None:
            problems.append(f"{task.id} ({task.title}): checked off but has no linked sub-issue")
            continue
        if not sub_issue_closed(task.sub_issue):
            problems.append(f"{task.id} ({task.title}): sub-issue {task.sub_issue} is not closed")
            continue
        dedicated = task.dedicated_branch
        if dedicated and not merged(repo, dedicated, branch):
            problems.append(
                f"{task.id} ({task.title}): branch {dedicated!r} is not merged into {branch}"
            )
    return not problems, problems, True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("--repo", default=".")
    args = parser.parse_args(argv)
    ok, problems, has_task_map = validate(args.number, repo=args.repo)
    if ok:
        print("no task map" if not has_task_map else "all tasks complete")
        return 0
    for problem in problems:
        print(problem, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
