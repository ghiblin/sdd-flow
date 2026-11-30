#!/usr/bin/env python3
"""Create or replace the `## Task Map` block of an SDD main issue. `sdd-flow-plan`-only.

Usage:
  set-task-map.py <issue-number> --task "<id>: <title> (branch: shared|dedicated:<name>; depends on: none|<id>,<id>,...)" [--task ... ]

Repeat `--task` once per task, in declaration order — `depends on` may only name an
earlier `--task`'s id (never itself or a later one), which rules out a cycle by
construction. Inserts the section right before `## Open decisions` if the issue has none
yet, or replaces an existing one wholesale (used by a "Request changes" repeat of the
split gate). Every task starts unlinked (`sub-issue: -`) and unchecked (`- [ ]`) — later
mutations are `link-task.py`/`check-task.py`, not this script. Refuses a shape error
(duplicate id, bad branch field, forward reference) before any `gh` call. Rewrites the
whole block (UTF-8, never an empty body); re-reads the issue afterward and exits non-zero
if it does not match what was written. CRLF bodies are read (and written back) as LF.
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


def set_task_map(number: int, tasks: list[task_map.Task]) -> None:
    task_map.validate_tasks(tasks)
    n = str(number)
    body = read_body(n)
    head, tail = task_map.split_for_write(n, body)
    content = "\n".join(task_map.render_task(t) for t in tasks)
    new_body = f"{head}{content}\n{tail}"
    if new_body == body:
        return
    run_gh(["issue", "edit", n, "--body-file", "-"], stdin=new_body)

    body_back = read_body(n)
    if body_back.strip() != new_body.strip():
        raise SystemExit(f"issue #{n}: body read back does not match what was written")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("--task", action="append", dest="tasks", required=True)
    args = parser.parse_args(argv)
    tasks = [task_map.parse_create_arg(t) for t in args.tasks]
    set_task_map(args.number, tasks)


if __name__ == "__main__":
    main()
