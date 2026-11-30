#!/usr/bin/env python3
"""Check off one Task Map task after its sub-issue closes. `sdd-flow-tdd`-only.

Usage:
  check-task.py <issue-number> --task <id>

Turns `- [ ] T1: ...` into `- [x] T1: ...`. No-op if already checked. Refuses if the
task has no linked `sub-issue:` yet, or if no such task id exists — this script only
flips the box; it does not itself verify the sub-issue is closed or, for a dedicated
branch, merged back (that is `validate-tasks.py`'s job). The caller is responsible for
having already closed the sub-issue (and merged its branch, if dedicated) before calling
this. Edits only that one line (UTF-8, never an empty body); re-reads the issue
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


def check_task(number: int, task_id: str) -> None:
    n = str(number)
    head, block, tail = task_map.split_existing_block(n, read_body(n))
    index, found = task_map.find_task(n, block, task_id)
    if found.done:
        return
    if found.sub_issue is None:
        raise SystemExit(
            f"issue #{n}: task {task_id!r} has no linked sub-issue yet — link it before checking it off"
        )
    block[index] = task_map.render_task(found._replace(done=True))
    new_body = head + "\n".join(block + tail)
    run_gh(["issue", "edit", n, "--body-file", "-"], stdin=new_body)

    body_back = read_body(n)
    if body_back.strip() != new_body.strip():
        raise SystemExit(f"issue #{n}: body read back does not match what was written")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("--task", required=True, dest="task_id")
    args = parser.parse_args(argv)
    check_task(args.number, args.task_id)


if __name__ == "__main__":
    main()
