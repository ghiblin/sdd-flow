#!/usr/bin/env python3
"""Fill in one Task Map task's `sub-issue:` field. `sdd-flow-tdd`-only.

Usage:
  link-task.py <issue-number> --task <id> --sub-issue <child>

Called right after `create-sub-issue.py` creates the sub-issue for that task. No-op if
the task is already linked to the same sub-issue. Refuses if the task is already linked
to a *different* sub-issue — relinking would silently orphan the old one — or if no such
task id exists. Edits only that one line (UTF-8, never an empty body); re-reads the issue
afterward and exits non-zero if it does not match what was written.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_map  # noqa: E402


def run_gh(args: list[str], stdin: str | None = None) -> str:
    """Run `gh` with UTF-8 stdin/stdout; exit non-zero on failure."""
    result = subprocess.run(
        ["gh", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"gh {' '.join(args[:2])} failed ({result.returncode})")
    return result.stdout.strip()


def read_body(number: str) -> str:
    return task_map.normalize(json.loads(run_gh(["issue", "view", number, "--json", "body"]))["body"])


def link_task(number: int, task_id: str, child: int) -> None:
    n = str(number)
    sub = f"#{child}"
    head, block, tail = task_map.split_existing_block(n, read_body(n))
    index, found = task_map.find_task(n, block, task_id)
    if found.sub_issue == sub:
        return
    if found.sub_issue is not None:
        raise SystemExit(
            f"issue #{n}: task {task_id!r} is already linked to {found.sub_issue}, not {sub}"
        )
    block[index] = task_map.render_task(found._replace(sub_issue=sub))
    new_body = head + "\n".join(block + tail)
    run_gh(["issue", "edit", n, "--body-file", "-"], stdin=new_body)

    body_back = read_body(n)
    if body_back.strip() != new_body.strip():
        raise SystemExit(f"issue #{n}: body read back does not match what was written")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("--task", required=True, dest="task_id")
    parser.add_argument("--sub-issue", required=True, type=int, dest="child")
    args = parser.parse_args(argv)
    link_task(args.number, args.task_id, args.child)


if __name__ == "__main__":
    main()
