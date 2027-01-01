"""Pure helpers for an SDD epic issue's `## Features` block (no I/O).

Imported by set-epic-features.py. Mirrors `scripts/task_map.py`'s shape and the same
cycle-free-by-construction rule, one level up: a Task Map orders file-level sub-issues
inside one feature; a Features block orders the feature issues inside one epic.

One feature per line:

    - [ ] F1: #<issue> <title> (depends on: none|F1,F2)

`id` is a stable local handle, declared in the order the epic plans to build the
features. `depends on` names only earlier-declared ids (never a forward reference or
itself), which rules out a cycle by construction — the same guarantee `task_map.py`
gives at the sub-issue level. The checkbox reflects whether `#<issue>` is closed; only
`set-epic-features.py` sets it, by querying each issue's live state, never from a flag.
"""
from __future__ import annotations

import re
from typing import NamedTuple, Tuple

MARKER = "## Features\n"
OPEN_DECISIONS = "## Open decisions\n"
ID_RE = r"[A-Za-z0-9_]+"
LINE_RE = re.compile(
    r"^- \[([ xX])\] (?P<id>" + ID_RE + r"): #(?P<issue>\d+) (?P<title>.+?) "
    r"\(depends on: (?P<deps>[^)]+)\)\s*$"
)
# The compact form `sdd-flow-epic` passes on `--feature` at write time: the checkbox
# is always computed live from the issue's own state, never taken from the CLI.
CREATE_RE = re.compile(
    r"^(?P<id>" + ID_RE + r"): #(?P<issue>\d+) (?P<title>.+?) \(depends on: (?P<deps>[^)]+)\)\s*$"
)
# A line at `#` to `######` level, or the sdd end marker, ends the block — same bound
# as `task_map.BLOCK_END_RE`/`open_decisions.BLOCK_END_RE`.
BLOCK_END_RE = re.compile(r"^(?:#{1,6}(?:[ \t]|$)|<!-- sdd:end)")


class Feature(NamedTuple):
    id: str
    issue: str
    title: str
    depends_on: Tuple[str, ...]
    done: bool


def normalize(body: str) -> str:
    """Read a CRLF body (saved by the GitHub web UI) as LF."""
    return body.replace("\r\n", "\n")


def _parse_deps(text: str) -> tuple[str, ...]:
    text = text.strip()
    if text == "none":
        return ()
    return tuple(part.strip() for part in text.split(",") if part.strip())


def render_feature(feature: Feature) -> str:
    box = "x" if feature.done else " "
    deps = ",".join(feature.depends_on) if feature.depends_on else "none"
    return (
        f"- [{box}] {feature.id}: #{feature.issue} {feature.title} "
        f"(depends on: {deps})"
    )


def parse_line(line: str) -> Feature | None:
    match = LINE_RE.match(line)
    if not match:
        return None
    return Feature(
        id=match["id"],
        issue=match["issue"],
        title=match["title"].strip(),
        depends_on=_parse_deps(match["deps"]),
        done=match.group(1) in ("x", "X"),
    )


def parse_create_arg(text: str) -> Feature:
    """Parse one `--feature` CLI value (no done state yet — always computed live)."""
    match = CREATE_RE.match(text.strip())
    if not match:
        raise SystemExit(
            f"--feature {text!r} does not match '<id>: #<issue> <title> "
            "(depends on: none|<id>,<id>,...)'"
        )
    return Feature(
        id=match["id"],
        issue=match["issue"],
        title=match["title"].strip(),
        depends_on=_parse_deps(match["deps"]),
        done=False,
    )


def validate_features(features: list[Feature]) -> None:
    """Exit non-zero on a malformed id/issue, a self-dependency or a forward reference.

    Every `depends_on` entry must already be in `seen` (features declared earlier in
    the list), so a cycle is impossible by construction — there is no separate graph
    walk, the same invariant `task_map.validate_tasks` relies on.
    """
    if not features:
        raise SystemExit("refusing to write a Features block with no features")
    seen: set[str] = set()
    seen_issues: set[str] = set()
    for feature in features:
        if not re.fullmatch(ID_RE, feature.id):
            raise SystemExit(f"feature id {feature.id!r} must be alphanumeric/underscore only")
        if feature.id in seen:
            raise SystemExit(f"duplicate feature id {feature.id!r}")
        if not feature.issue.isdigit():
            raise SystemExit(f"feature {feature.id}: issue must be a number, got {feature.issue!r}")
        if feature.issue in seen_issues:
            raise SystemExit(f"feature {feature.id}: issue #{feature.issue} is already in this block")
        for dep in feature.depends_on:
            if dep == feature.id:
                raise SystemExit(f"feature {feature.id}: cannot depend on itself")
            if dep not in seen:
                raise SystemExit(
                    f"feature {feature.id}: depends on {dep!r}, which is not an "
                    "earlier-declared feature id"
                )
        seen.add(feature.id)
        seen_issues.add(feature.issue)


def split_for_write(number: str, body: str) -> tuple[str, str]:
    """(head through the point new feature lines go, tail from the next boundary).

    Mirrors `task_map.split_for_write`. If `## Features` already exists, `head` ends
    at its heading and `tail` starts at the next boundary (replacing old content). If
    it doesn't, `head` ends right before `## Open decisions` and `tail` starts at
    `## Open decisions` itself. Only `set-epic-features.py` calls this.
    """
    body = normalize(body)
    if not body.strip():
        raise SystemExit(f"issue #{number}: refusing to write an empty body — gh issue view likely failed")
    if body.count(MARKER) > 1:
        raise SystemExit(f"issue #{number}: expected at most one '## Features' heading in the body")
    if MARKER in body:
        head, rest = body.split(MARKER)
        lines = rest.split("\n")
        end = next((i for i, line in enumerate(lines) if BLOCK_END_RE.match(line)), len(lines))
        return head + MARKER, "\n".join(lines[end:])
    if body.count(OPEN_DECISIONS) != 1:
        raise SystemExit(f"issue #{number}: expected exactly one '## Open decisions' heading in the body")
    head, rest = body.split(OPEN_DECISIONS)
    return head + MARKER, OPEN_DECISIONS + rest


def split_existing_block(number: str, body: str) -> tuple[str, list[str], list[str]]:
    """(head through the heading, every line of the block, the rest) — requires the block to exist."""
    body = normalize(body)
    if not body.strip():
        raise SystemExit(f"issue #{number}: refusing to write an empty body — gh issue view likely failed")
    if body.count(MARKER) != 1:
        raise SystemExit(
            f"issue #{number}: expected exactly one '## Features' heading in the body — "
            "has sdd-flow-epic's step 5 actually run for this issue?"
        )
    head, rest = body.split(MARKER)
    lines = rest.split("\n")
    end = next((i for i, line in enumerate(lines) if BLOCK_END_RE.match(line)), len(lines))
    return head + MARKER, lines[:end], lines[end:]


def parse_features(number: str, body: str) -> list[Feature]:
    """Every feature in the body's `## Features` block, in declaration order — `[]` if absent."""
    body = normalize(body)
    if MARKER not in body:
        return []
    _, block, _ = split_existing_block(number, body)
    features = []
    for line in block:
        if not line.startswith("- ["):
            continue
        feature = parse_line(line)
        if feature is None:
            raise SystemExit(f"issue #{number}: malformed Features line: {line!r}")
        features.append(feature)
    return features


__all__ = [
    "Feature", "normalize", "render_feature", "parse_line", "parse_create_arg",
    "validate_features", "split_for_write", "split_existing_block", "parse_features",
]
