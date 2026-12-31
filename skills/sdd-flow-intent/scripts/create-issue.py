#!/usr/bin/env python3
"""Create an SDD main issue from templates/main-issue.md and print its number.

Usage:
  create-issue.py --slug <kebab-slug> --intent "<one/two sentences>" \
      --spec-file docs/specs/<topic>/<file>.md [--spec-file ...] \
      [--why "<the problem/motivation>"] \
      [--rule "<a constraint or guardrail>" ...] [--done "<a verification criterion>" ...] \
      [--decision "<question>" ...] [--resolved-decision "<question> -> <resolution>" ...] \
      [--tier {0,1,2}] [--reuse-issue <existing-issue-number>]

Creates the issue with the `sdd:feature` and `sdd:stage:planning` labels
(plus `sdd:tier:<n>` when `--tier` is given — the tier the user confirmed for
the sdd-flow tier_classifier.py proposal), then rewrites the whole body once
with the real number in `**Branch:**`.

`--reuse-issue <n>` repurposes an existing issue instead of creating a new
one — `sdd-flow-intent`'s Follow-up re-entry passes the `sdd:follow-up` issue
being refined, so a single-piece refine turns that issue into the main issue
in place rather than filing a new one and closing the old. No `gh issue
create` runs; the script edits `<n>` instead: title becomes `--slug`, body
becomes the rendered template, the usual labels (`sdd:feature`,
`sdd:stage:planning`, `sdd:tier:<n>` if given) are added and `sdd:follow-up`
is removed. The re-read verification below still applies, plus a check that
`sdd:follow-up` is actually gone.

The issue body is the 4-part intent framework ("How the Top 1% Use Claude",
Anthropic's own published usage study): **What** is `--intent` itself (the
existing single-line `**Intent:**` field — no separate flag, since restating
it under a new heading would only duplicate it); **Why** is `--why`; **Rules**
is the repeatable `--rule` bullets; **Definition of done** is the repeatable
`--done` bullets. Each of the three new fields is optional and renders
`_none_` when omitted, the same honest-placeholder convention `## Open
decisions` and `## Plan` already use — but `sdd-flow-intent`'s own Challenge
loop is expected to always have something for Why and Definition of done by
the time it calls this script; only Rules may legitimately be `_none_` for an
intent with no constraint beyond the obvious.

`--decision` adds an open (unchecked) question. `--resolved-decision` adds a
question already settled by the intent's Challenge loop, in the exact
`<question> -> <resolution>` form `open_decisions.py` uses for a checked
line — rendered before any open `--decision` lines. Use `->` (not the
rendered `→`) on the command line; `open_decisions.resolved()` renders the
real arrow.

Re-reads the issue and exits non-zero if the body or labels do not match; any
failure after the issue exists names it, so it is fixed rather than duplicated.
Intent, why, spec files, rules, done criteria and decisions must each be a
single line.
"""
from __future__ import annotations

import argparse
import json
import re
import string
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent / "scripts"))
from open_decisions import new_question_text, resolved, single_line  # noqa: E402

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "main-issue.md"
LABELS = ["sdd:feature", "sdd:stage:planning"]
REUSE_LABEL_TO_REMOVE = "sdd:follow-up"
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RESOLVED_SEP = "->"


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


def _parse_resolved(raw: str) -> tuple[str, str]:
    if RESOLVED_SEP not in raw:
        raise SystemExit(f"a --resolved-decision must contain '{RESOLVED_SEP}': {raw!r}")
    question, _, resolution = raw.partition(RESOLVED_SEP)
    return new_question_text(question), single_line(resolution, "resolution")


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "_none_"


def render(
    slug: str,
    intent: str,
    spec_files: list[str],
    decisions: list[str],
    resolved_decisions: list[str],
    number: str,
    why: str = "",
    rules: list[str] | None = None,
    done: list[str] | None = None,
) -> str:
    resolved_lines = [resolved(*_parse_resolved(r)) for r in resolved_decisions]
    open_lines = [f"- [ ] {d}" for d in decisions]
    lines = resolved_lines + open_lines or ["- [ ] _none_"]
    return string.Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        intent=intent,
        slug=slug,
        number=number,
        spec_files=", ".join(spec_files),
        why=why.strip() or "_none_",
        rules=_bullets(rules or []),
        done=_bullets(done or []),
        decisions="\n".join(lines),
    )


def create_issue(
    slug: str,
    intent: str,
    spec_files: list[str],
    decisions: list[str],
    resolved_decisions: list[str] | None = None,
    tier: int | None = None,
    why: str = "",
    rules: list[str] | None = None,
    done: list[str] | None = None,
    reuse_issue: int | None = None,
) -> int:
    resolved_decisions = resolved_decisions or []
    rules = rules or []
    done = done or []
    if not SLUG_RE.match(slug):
        raise SystemExit(f"slug '{slug}' is not kebab-case")
    if not intent.strip() or not spec_files:
        raise SystemExit("refusing to create an issue without an intent and spec files")
    for text in [intent, why, *spec_files, *decisions, *rules, *done]:
        if "\n" in text.strip():
            raise SystemExit(f"each intent, why, spec file, rule, done criterion and decision must be one line: {text!r}")
    for text in [intent, *spec_files, *decisions]:
        if not text.strip():
            raise SystemExit(f"each intent, spec file and decision must be one non-empty line: {text!r}")
    for raw in resolved_decisions:
        if "\n" in raw.strip():
            raise SystemExit(f"each resolved decision must be one non-empty line: {raw!r}")
    intent = intent.strip()
    why = why.strip()
    spec_files = [f.strip() for f in spec_files]
    decisions = [d.strip() for d in decisions]
    rules = [r.strip() for r in rules]
    done = [d.strip() for d in done]
    resolved_decisions = [r.strip() for r in resolved_decisions]
    for raw in resolved_decisions:  # validate shape up front, before anything is created
        _parse_resolved(raw)

    if tier is not None and tier not in (0, 1, 2):
        raise SystemExit(f"tier must be 0, 1 or 2, got {tier!r}")
    labels = [*LABELS, f"sdd:tier:{tier}"] if tier is not None else LABELS

    if reuse_issue is not None:
        number = str(reuse_issue)
        body = render(slug, intent, spec_files, decisions, resolved_decisions, number=number, why=why, rules=rules, done=done)
        label_args = [a for label in labels for a in ("--add-label", label)]
        edit_args = [
            "issue", "edit", number,
            "--title", slug,
            *label_args,
            "--remove-label", REUSE_LABEL_TO_REMOVE,
            "--body-file", "-",
        ]
        try:
            run_gh(edit_args, stdin=body)
        except SystemExit as err:
            raise SystemExit(
                f"issue #{number} was not fully repurposed ({err.code}): "
                "fix that issue instead of creating another"
            )
    else:
        draft = render(slug, intent, spec_files, decisions, resolved_decisions, number="<issue-number>", why=why, rules=rules, done=done)
        label_args = [a for label in labels for a in ("--label", label)]
        url = run_gh(["issue", "create", "--title", slug, *label_args, "--body-file", "-"], stdin=draft)
        match = re.search(r"/issues/(\d+)\s*$", url)
        if not match:
            raise SystemExit(
                f"an issue was created but its number could not be read from gh output {url!r}: "
                "find and fix that issue instead of creating another"
            )
        number = match.group(1)

        body = render(slug, intent, spec_files, decisions, resolved_decisions, number=number, why=why, rules=rules, done=done)
        try:
            run_gh(["issue", "edit", number, "--body-file", "-"], stdin=body)
        except SystemExit as err:
            raise SystemExit(
                f"issue #{number} was created but its body was not finalized ({err.code}): "
                "fix that issue instead of creating another"
            )

    try:
        issue = json.loads(run_gh(["issue", "view", number, "--json", "body,labels"]))
        labels = {label["name"] for label in issue["labels"]}
        read_back = issue["body"]
    except (SystemExit, ValueError, KeyError, TypeError) as err:
        detail = err.code if isinstance(err, SystemExit) else repr(err)
        verb = "repurposed" if reuse_issue is not None else "created and its body written"
        raise SystemExit(
            f"issue #{number} was {verb}, but it could not be verified "
            f"({detail}): check that issue instead of creating another"
        )
    fix = "fix that issue instead of creating another"
    if read_back.strip() != body.strip():
        raise SystemExit(f"issue #{number}: body read back does not match what was written: {fix}")
    expected = {*LABELS, f"sdd:tier:{tier}"} if tier is not None else set(LABELS)
    if not expected <= labels:
        raise SystemExit(f"issue #{number}: labels {sorted(labels)} missing one of {sorted(expected)}: {fix}")
    if reuse_issue is not None and REUSE_LABEL_TO_REMOVE in labels:
        raise SystemExit(f"issue #{number}: {REUSE_LABEL_TO_REMOVE} label is still present: {fix}")
    return int(number)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slug", required=True)
    parser.add_argument("--intent", required=True)
    parser.add_argument("--spec-file", action="append", required=True, dest="spec_files")
    parser.add_argument("--why", default="")
    parser.add_argument("--rule", action="append", default=[], dest="rules")
    parser.add_argument("--done", action="append", default=[], dest="done")
    parser.add_argument("--decision", action="append", default=[], dest="decisions")
    parser.add_argument(
        "--resolved-decision", action="append", default=[], dest="resolved_decisions"
    )
    parser.add_argument("--tier", type=int, choices=[0, 1, 2], default=None)
    parser.add_argument("--reuse-issue", type=int, default=None)
    args = parser.parse_args(argv)
    print(
        create_issue(
            args.slug,
            args.intent,
            args.spec_files,
            args.decisions,
            args.resolved_decisions,
            args.tier,
            args.why,
            args.rules,
            args.done,
            args.reuse_issue,
        )
    )


if __name__ == "__main__":
    main()
