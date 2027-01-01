#!/usr/bin/env python3
"""Create or replace the `## Features` block of an SDD epic issue. `sdd-flow-epic`-only.

Usage:
  set-epic-features.py <epic-issue-number> --feature "<id>: #<issue> <title> (depends on: none|<id>,<id>,...)" [--feature ...]

Repeat `--feature` once per linked feature, in the declared build order — `depends on`
may only name an earlier `--feature`'s id (never itself or a later one), which rules
out a cycle by construction, the same way `sdd-flow-plan`'s own Task Map does one level
down. Each feature's checkbox is never taken from the CLI: this script queries
`#<issue>`'s live state (`gh issue view --json state`) and renders `[x]` only when it
is CLOSED. Inserts the section right before `## Open decisions` if the epic has none
yet, or replaces an existing one wholesale (a re-run, or a requested reorder). Refuses
a shape error (duplicate id, bad issue number, self-dependency, forward reference,
duplicate issue) before any `gh` call. Rewrites the whole block (UTF-8, never an empty
body); re-reads the issue afterward and exits non-zero if it does not match what was
written. CRLF bodies are read (and written back) as LF.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import epic_features  # noqa: E402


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
    return epic_features.normalize(json.loads(run_gh(["issue", "view", number, "--json", "body"]))["body"])


def issue_is_closed(issue: str) -> bool:
    state = json.loads(run_gh(["issue", "view", issue, "--json", "state"]))["state"]
    return state == "CLOSED"


def set_epic_features(number: int, features: list[epic_features.Feature]) -> None:
    epic_features.validate_features(features)
    resolved = [f._replace(done=issue_is_closed(f.issue)) for f in features]
    n = str(number)
    body = read_body(n)
    head, tail = epic_features.split_for_write(n, body)
    content = "\n".join(epic_features.render_feature(f) for f in resolved)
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
    parser.add_argument("--feature", action="append", dest="features", required=True)
    args = parser.parse_args(argv)
    features = [epic_features.parse_create_arg(f) for f in args.features]
    set_epic_features(args.number, features)


if __name__ == "__main__":
    main()
