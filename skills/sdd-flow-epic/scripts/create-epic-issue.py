#!/usr/bin/env python3
"""Create an SDD epic issue from templates/epic-issue.md and print its number.

Usage:
  create-epic-issue.py --slug <kebab-slug> \
      --use-case "<concrete use case>" [--use-case ...] \
      [--why "<the problem/motivation>"] \
      [--rule "<a constraint or guardrail>" ...] \
      [--component "<module/service> (existing|new)" ...] \
      [--data-model "<entity> (new|update: <field(s)>)" ...] \
      [--done "<a use-case-specific verification criterion>" ...] \
      [--decision "<question>" ...] [--resolved-decision "<question> -> <resolution>" ...]

Creates the issue with the `sdd:epic` and `sdd:epic-stage:planning` labels, then
rewrites the whole body once with the real number in `**Branch:**`. Requires at
least two `--use-case` entries — a single use case is a feature, not an epic; run
`sdd-flow-intent` for that instead.

The epic's own `## Definition of done` always opens with the one bullet every epic
shares regardless of its use cases: every linked feature issue closed and merged
into the epic branch, and the epic branch merged into `main`. `--done` adds any
use-case-specific criteria after it; it may be omitted entirely.

`--decision` adds an open (unchecked) `## Open decisions` question.
`--resolved-decision` adds one already settled by the epic's own Challenge loop, in
the exact `<question> -> <resolution>` form `create-issue.py` uses.

Re-reads the issue and exits non-zero if the body or labels do not match; any
failure after the issue exists names it, so it is fixed rather than duplicated.
Every use case, why, rule, component, data-model bullet, done criterion and
decision must each be a single line.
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

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "epic-issue.md"
LABELS = ["sdd:epic", "sdd:epic-stage:planning"]
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
RESOLVED_SEP = "->"
BASE_DONE = (
    "Every linked feature issue is closed and merged into the epic branch, "
    "and the epic branch is merged into main."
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


def _parse_resolved(raw: str) -> tuple[str, str]:
    if RESOLVED_SEP not in raw:
        raise SystemExit(f"a --resolved-decision must contain '{RESOLVED_SEP}': {raw!r}")
    question, _, resolution = raw.partition(RESOLVED_SEP)
    return new_question_text(question), single_line(resolution, "resolution")


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "_none_"


def render(
    slug: str,
    use_cases: list[str],
    decisions: list[str],
    resolved_decisions: list[str],
    number: str,
    why: str = "",
    rules: list[str] | None = None,
    components: list[str] | None = None,
    data_model: list[str] | None = None,
    done: list[str] | None = None,
) -> str:
    resolved_lines = [resolved(*_parse_resolved(r)) for r in resolved_decisions]
    open_lines = [f"- [ ] {d}" for d in decisions]
    lines = resolved_lines + open_lines or ["- [ ] _none_"]
    intent = "; ".join(use_cases)
    return string.Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        intent=intent,
        slug=slug,
        number=number,
        use_cases=_bullets(use_cases),
        why=why.strip() or "_none_",
        rules=_bullets(rules or []),
        components=_bullets(components or []),
        data_model=_bullets(data_model or []),
        done=_bullets([BASE_DONE, *(done or [])]),
        decisions="\n".join(lines),
    )


def create_epic_issue(
    slug: str,
    use_cases: list[str],
    decisions: list[str],
    resolved_decisions: list[str] | None = None,
    why: str = "",
    rules: list[str] | None = None,
    components: list[str] | None = None,
    data_model: list[str] | None = None,
    done: list[str] | None = None,
) -> int:
    resolved_decisions = resolved_decisions or []
    rules = rules or []
    components = components or []
    data_model = data_model or []
    done = done or []
    if not SLUG_RE.match(slug):
        raise SystemExit(f"slug '{slug}' is not kebab-case")
    if len(use_cases) < 2:
        raise SystemExit(
            "refusing to create an epic with fewer than 2 use cases — "
            "a single use case is a feature; run sdd-flow-intent instead"
        )
    for text in [why, *use_cases, *decisions, *rules, *components, *data_model, *done]:
        if "\n" in text.strip():
            raise SystemExit(
                f"each use case, why, rule, component, data-model bullet, done "
                f"criterion and decision must be one line: {text!r}"
            )
    for text in [*use_cases, *decisions]:
        if not text.strip():
            raise SystemExit(f"each use case and decision must be one non-empty line: {text!r}")
    for raw in resolved_decisions:
        if "\n" in raw.strip():
            raise SystemExit(f"each resolved decision must be one non-empty line: {raw!r}")
    use_cases = [u.strip() for u in use_cases]
    why = why.strip()
    rules = [r.strip() for r in rules]
    components = [c.strip() for c in components]
    data_model = [d.strip() for d in data_model]
    done = [d.strip() for d in done]
    decisions = [d.strip() for d in decisions]
    resolved_decisions = [r.strip() for r in resolved_decisions]
    for raw in resolved_decisions:  # validate shape up front, before anything is created
        _parse_resolved(raw)

    draft = render(slug, use_cases, decisions, resolved_decisions, number="<issue-number>",
                    why=why, rules=rules, components=components, data_model=data_model, done=done)
    label_args = [a for label in LABELS for a in ("--label", label)]
    url = run_gh(["issue", "create", "--title", slug, *label_args, "--body-file", "-"], stdin=draft)
    match = re.search(r"/issues/(\d+)\s*$", url)
    if not match:
        raise SystemExit(
            f"an epic issue was created but its number could not be read from gh output {url!r}: "
            "find and fix that issue instead of creating another"
        )
    number = match.group(1)

    body = render(slug, use_cases, decisions, resolved_decisions, number=number,
                   why=why, rules=rules, components=components, data_model=data_model, done=done)
    try:
        run_gh(["issue", "edit", number, "--body-file", "-"], stdin=body)
    except SystemExit as err:
        raise SystemExit(
            f"epic issue #{number} was created but its body was not finalized ({err.code}): "
            "fix that issue instead of creating another"
        )

    try:
        issue = json.loads(run_gh(["issue", "view", number, "--json", "body,labels"]))
        labels = {label["name"] for label in issue["labels"]}
        read_back = issue["body"]
    except (SystemExit, ValueError, KeyError, TypeError) as err:
        detail = err.code if isinstance(err, SystemExit) else repr(err)
        raise SystemExit(
            f"epic issue #{number} was created and its body written, but it could not be "
            f"verified ({detail}): check that issue instead of creating another"
        )
    fix = "fix that issue instead of creating another"
    if read_back.strip() != body.strip():
        raise SystemExit(f"epic issue #{number}: body read back does not match what was written: {fix}")
    if not set(LABELS) <= labels:
        raise SystemExit(f"epic issue #{number}: labels {sorted(labels)} missing one of {sorted(LABELS)}: {fix}")
    return int(number)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slug", required=True)
    parser.add_argument("--use-case", action="append", required=True, dest="use_cases")
    parser.add_argument("--why", default="")
    parser.add_argument("--rule", action="append", default=[], dest="rules")
    parser.add_argument("--component", action="append", default=[], dest="components")
    parser.add_argument("--data-model", action="append", default=[], dest="data_model")
    parser.add_argument("--done", action="append", default=[], dest="done")
    parser.add_argument("--decision", action="append", default=[], dest="decisions")
    parser.add_argument(
        "--resolved-decision", action="append", default=[], dest="resolved_decisions"
    )
    args = parser.parse_args(argv)
    print(
        create_epic_issue(
            args.slug,
            args.use_cases,
            args.decisions,
            args.resolved_decisions,
            args.why,
            args.rules,
            args.components,
            args.data_model,
            args.done,
        )
    )


if __name__ == "__main__":
    main()
