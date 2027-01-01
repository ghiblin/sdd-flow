#!/usr/bin/env python3
"""Move an SDD epic issue to a stage: swap the `sdd:epic-stage:*` label and the
`**Stage:**` line. `sdd-flow-epic`-only.

Usage:
  set-epic-stage.py <epic-issue-number> <planning|ready-to-merge>

`ready-to-merge` is allowed only from `planning` (or again from `ready-to-merge`, a
no-op re-run), and only when every feature sub-issue nested under the epic is
`CLOSED` (queried live via the GraphQL `subIssues`, never trusted from a flag or
from the `## Features` block's own checkboxes, which a body edit alone cannot keep
in sync with GitHub's real issue state). Rewrites only the body's `**Stage:**` line
(UTF-8, never an empty body); re-reads the issue and exits non-zero if the label or
body does not match. CRLF bodies are read (and written back) as LF.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

STAGES = ["planning", "ready-to-merge"]
STAGE_PREFIX = "sdd:epic-stage:"
STAGE_LINE_RE = re.compile(r"^\*\*Stage:\*\* .*$", re.MULTILINE)
SUB_ISSUES = (
    "query($id:ID!){ node(id:$id){ ... on Issue {"
    " subIssues(first:100){ nodes{ number state } } } } }"
)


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


def read_issue(number: str) -> tuple[str, set[str], str]:
    issue = json.loads(run_gh(["issue", "view", number, "--json", "id,body,labels"]))
    # CRLF bodies (saved by the GitHub web UI) are read as LF.
    return issue["id"], issue["body"].replace("\r\n", "\n"), {l["name"] for l in issue["labels"]}


def open_linked_features(issue_id: str) -> list[int]:
    data = json.loads(run_gh(["api", "graphql", "-f", f"query={SUB_ISSUES}", "-f", f"id={issue_id}"]))
    nodes = data["data"]["node"]["subIssues"]["nodes"]
    return [n["number"] for n in nodes if n["state"] == "OPEN"]


def check_transition(number: str, stage: str, current: set[str], issue_id: str) -> None:
    if stage != "ready-to-merge":
        return
    if not current & {"planning", "ready-to-merge"}:
        raise SystemExit(f"epic #{number}: ready-to-merge is allowed only from planning or ready-to-merge")
    open_features = open_linked_features(issue_id)
    if open_features:
        listing = ", ".join(f"#{n}" for n in open_features)
        raise SystemExit(f"epic #{number}: still has open linked features: {listing}")


def set_epic_stage(number: int, stage: str) -> None:
    if stage not in STAGES:
        raise SystemExit(f"unknown stage '{stage}': expected one of {STAGES}")
    n = str(number)
    target = STAGE_PREFIX + stage

    issue_id, body, labels = read_issue(n)
    if not body.strip():
        raise SystemExit(f"epic #{n}: refusing to write an empty body — gh issue view likely failed")
    if len(STAGE_LINE_RE.findall(body)) != 1:
        raise SystemExit(f"epic #{n}: expected exactly one **Stage:** line in the body")
    current = {l[len(STAGE_PREFIX):] for l in labels if l.startswith(STAGE_PREFIX)}
    check_transition(n, stage, current, issue_id)
    new_body = STAGE_LINE_RE.sub(f"**Stage:** {stage}", body)

    if new_body != body:
        run_gh(["issue", "edit", n, "--body-file", "-"], stdin=new_body)
    stale = sorted(l for l in labels if l.startswith(STAGE_PREFIX) and l != target)
    if stale or target not in labels:
        label_args = ["--add-label", target]
        if stale:
            label_args += ["--remove-label", ",".join(stale)]
        run_gh(["issue", "edit", n, *label_args])

    _, body_back, labels_back = read_issue(n)
    if body_back.strip() != new_body.strip():
        raise SystemExit(f"epic #{n}: body read back does not match what was written")
    stage_labels = {l for l in labels_back if l.startswith(STAGE_PREFIX)}
    if stage_labels != {target}:
        raise SystemExit(f"epic #{n}: stage labels {sorted(stage_labels)}, expected ['{target}']")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("number", type=int)
    parser.add_argument("stage", choices=STAGES)
    args = parser.parse_args(argv)
    set_epic_stage(args.number, args.stage)


if __name__ == "__main__":
    main()
