#!/usr/bin/env python3
"""Link an SDD feature's main issue to an epic: used by `sdd-flow-intent` right after
it creates a feature issue inside an epic-scoped intent, and by `sdd-flow-epic` to
link an already-existing feature issue to an epic it is planning.

Usage:
  link-epic-feature.py <epic-issue-number> <feature-issue-number>

Requires the epic issue to carry `sdd:epic` and be OPEN, and the feature issue to
carry `sdd:feature`. Rewrites the feature issue's `**Epic:**` line (every main issue
has one, rendered `_none_` by `create-issue.py`'s template) to `#<epic>`, adds the
`sdd:epic-feature` label, and nests the feature as a GitHub sub-issue of the epic
(the same `addSubIssue` GraphQL mutation `create-sub-issue.py` uses one level down,
for task sub-issues) — so `set-epic-stage.py`'s `subIssues` query can find it.

Idempotent: a feature already linked to this same epic is left as-is (after
confirming the label and the nesting are also already correct) rather than erroring
or re-nesting. A feature already linked to a *different* epic is refused — move it
by hand if that is really intended. Re-reads the feature issue afterward and exits
non-zero if the body, label or nesting does not match. CRLF bodies are read (and
written back) as LF.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys

EPIC_LINE_RE = re.compile(r"^\*\*Epic:\*\*(.*)$", re.MULTILINE)
LABEL = "sdd:epic-feature"
ADD_SUB_ISSUE = (
    "mutation($p:ID!,$c:ID!){ addSubIssue(input:{issueId:$p, subIssueId:$c})"
    "{ issue{ number } } }"
)
PARENT = "query($id:ID!){ node(id:$id){ ... on Issue { parent { number } } } }"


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


def node_id(number: str) -> str:
    return json.loads(run_gh(["issue", "view", number, "--json", "id"]))["id"]


def parent_number(issue_id: str) -> int | None:
    data = json.loads(run_gh(["api", "graphql", "-f", f"query={PARENT}", "-f", f"id={issue_id}"]))
    parent = data["data"]["node"]["parent"]
    return parent["number"] if parent else None


def link_epic_feature(epic: int, feature: int) -> None:
    e, f = str(epic), str(feature)

    epic_issue = json.loads(run_gh(["issue", "view", e, "--json", "state,labels"]))
    epic_labels = {l["name"] for l in epic_issue["labels"]}
    if "sdd:epic" not in epic_labels:
        raise SystemExit(f"issue #{e} does not carry sdd:epic — it is not an epic issue")
    if epic_issue["state"] != "OPEN":
        raise SystemExit(f"epic #{e} is not open")

    feature_issue = json.loads(run_gh(["issue", "view", f, "--json", "labels,body"]))
    feature_labels = {l["name"] for l in feature_issue["labels"]}
    if "sdd:feature" not in feature_labels:
        raise SystemExit(f"issue #{f} does not carry sdd:feature — it is not a feature main issue")

    body = feature_issue["body"].replace("\r\n", "\n")
    if not body.strip():
        raise SystemExit(f"issue #{f}: refusing to edit an empty body — gh issue view likely failed")
    matches = EPIC_LINE_RE.findall(body)
    if len(matches) != 1:
        raise SystemExit(f"issue #{f}: expected exactly one **Epic:** line in the body")
    current = matches[0].strip()
    if current not in ("_none_", "", f"#{e}"):
        raise SystemExit(f"issue #{f} is already linked to epic {current}, not #{e}")

    new_body = EPIC_LINE_RE.sub(f"**Epic:** #{e}", body)
    if new_body != body:
        run_gh(["issue", "edit", f, "--body-file", "-"], stdin=new_body)

    if LABEL not in feature_labels:
        run_gh(["issue", "edit", f, "--add-label", LABEL])

    epic_id = node_id(e)
    feature_id = node_id(f)
    if parent_number(feature_id) != epic:
        try:
            run_gh(["api", "graphql", "-f", f"query={ADD_SUB_ISSUE}", "-f", f"p={epic_id}", "-f", f"c={feature_id}"])
        except SystemExit as err:
            raise SystemExit(f"issue #{f} was not nested under epic #{e} ({err.code}): report the un-nested feature")

    body_back = json.loads(run_gh(["issue", "view", f, "--json", "body"]))["body"]
    if body_back.strip() != new_body.strip():
        raise SystemExit(f"issue #{f}: body read back does not match what was written")
    labels_back = {l["name"] for l in json.loads(run_gh(["issue", "view", f, "--json", "labels"]))["labels"]}
    if LABEL not in labels_back:
        raise SystemExit(f"issue #{f}: {LABEL} label is missing after the edit")
    if parent_number(feature_id) != epic:
        raise SystemExit(f"issue #{f} is not nested under epic #{e}: report the un-nested feature")


def main(argv: list[str] | None = None) -> None:
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) != 2:
        raise SystemExit("usage: link-epic-feature.py <epic-issue-number> <feature-issue-number>")
    link_epic_feature(int(argv[0]), int(argv[1]))


if __name__ == "__main__":
    main()
