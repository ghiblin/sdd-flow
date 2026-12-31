#!/usr/bin/env python3
"""Close an `sdd:follow-up` issue once its content has been split into new main issues.

Usage:
  close-follow-up.py <follow-up-number> --refined-into <main-issue-number> [--refined-into ...]

Only `sdd-flow-intent`'s Follow-up re-entry calls this, and only on the split path —
the Complexity gate found the follow-up's content decomposes into independent
pieces, each getting its own new main issue via `create-issue.py` (repeat
`--refined-into` once per piece). A single-piece refine instead reuses the
follow-up issue itself as the main issue (`create-issue.py --reuse-issue`) and
never calls this script — there is nothing left to close. It refuses (exit 1,
reason on stderr) unless `<follow-up-number>` is an open issue carrying
`sdd:follow-up`. It posts a comment `Refined into #<n>` (or `Refined into #<a>,
#<b>` for a split), so GitHub cross-links the issues, then runs `gh issue close
<follow-up-number> --reason completed` and re-reads the issue, failing if its
state is not CLOSED. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

LABEL = "sdd:follow-up"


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


def _view(number: int) -> dict:
    return json.loads(run_gh(["issue", "view", str(number), "--json", "state,labels"]))


def close_follow_up(follow_up: int, refined_into: list[int]) -> str:
    if not refined_into:
        raise SystemExit("refusing to close a follow-up issue without --refined-into")
    issue = _view(follow_up)
    if issue["state"] != "OPEN":
        raise SystemExit(f"#{follow_up} is not open (state {issue['state']})")
    labels = {label["name"] for label in issue.get("labels", [])}
    if LABEL not in labels:
        raise SystemExit(f"#{follow_up} has no {LABEL} label")
    joined = ", ".join(f"#{n}" for n in refined_into)
    run_gh(["issue", "comment", str(follow_up), "--body", f"Refined into {joined}"])
    run_gh(["issue", "close", str(follow_up), "--reason", "completed"])
    state = _view(follow_up)["state"]
    if state != "CLOSED":
        raise SystemExit(f"#{follow_up} close did not land: state is {state}")
    return f"#{follow_up} closed (refined into {joined})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("follow_up", type=int)
    parser.add_argument("--refined-into", type=int, action="append", required=True)
    args = parser.parse_args(argv)
    print(close_follow_up(args.follow_up, args.refined_into))
    return 0


if __name__ == "__main__":
    sys.exit(main())
