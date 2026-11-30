"""Pure helpers for an SDD main issue's `## Task Map` block (no I/O).

Imported by set-task-map.py, link-task.py, check-task.py and validate-tasks.py. A Task
Map is optional: most issues never have one — `sdd-flow-plan` only writes it when its
size/split gate decides the plan is wide enough to split into sub-tasks. When present, it
is a new top-level section placed immediately before `## Open decisions`, never nested
inside `## Plan`, so the existing `## Plan`/`## Open decisions` parsers (`set-plan.py`,
`open_decisions.py`) need no change and a non-split issue is completely unaffected.

One task per line:

    - [ ] T1: <title> (branch: shared|dedicated:<name>; depends on: none|T1,T2; sub-issue: -|#<n>)

`id` is a stable local handle — real sub-issue numbers don't exist until `sdd-flow-tdd`
creates them. `depends on` names only earlier-declared ids (never a forward reference or
itself), which rules out a cycle by construction. The checkbox is `[x]` only once that
task's sub-issue is closed and, for a dedicated branch, merged back into the feature
branch — `validate-tasks.py` is what actually confirms that; this module only parses,
renders and validates the shape of the block.
"""
from __future__ import annotations

import re
from typing import NamedTuple, Optional, Tuple

MARKER = "## Task Map\n"
OPEN_DECISIONS = "## Open decisions\n"
ID_RE = r"[A-Za-z0-9_]+"
LINE_RE = re.compile(
    r"^- \[([ xX])\] (?P<id>" + ID_RE + r"): (?P<title>.+?) \(branch: (?P<branch>[^;]+); "
    r"depends on: (?P<deps>[^;]+); sub-issue: (?P<sub>[^)]+)\)\s*$"
)
# The compact form `sdd-flow-plan` passes on `--task` at creation time: no sub-issue,
# no done state yet (both always start as "-" / unchecked).
CREATE_RE = re.compile(
    r"^(?P<id>" + ID_RE + r"): (?P<title>.+?) \(branch: (?P<branch>[^;]+); "
    r"depends on: (?P<deps>[^)]+)\)\s*$"
)
DEDICATED_RE = re.compile(r"^dedicated:(?P<name>\S+)$")
# A line at `#` to `######` level, or the sdd end marker, ends the block — same bound as
# `open_decisions.BLOCK_END_RE`, since a Task Map is a plain checklist with no need for
# `## Plan`'s looser `###`+-subheading allowance.
BLOCK_END_RE = re.compile(r"^(?:#{1,6}(?:[ \t]|$)|<!-- sdd:end)")


class Task(NamedTuple):
    id: str
    title: str
    branch: str  # "shared" or "dedicated:<name>"
    depends_on: Tuple[str, ...]
    sub_issue: Optional[str]  # None means unlinked ("-" on the line)
    done: bool

    @property
    def dedicated_branch(self) -> Optional[str]:
        match = DEDICATED_RE.match(self.branch)
        return match.group("name") if match else None


def normalize(body: str) -> str:
    """Read a CRLF body (saved by the GitHub web UI) as LF."""
    return body.replace("\r\n", "\n")


def _parse_deps(text: str) -> tuple[str, ...]:
    text = text.strip()
    if text == "none":
        return ()
    return tuple(part.strip() for part in text.split(",") if part.strip())


def render_task(task: Task) -> str:
    box = "x" if task.done else " "
    deps = ",".join(task.depends_on) if task.depends_on else "none"
    sub = task.sub_issue if task.sub_issue else "-"
    return f"- [{box}] {task.id}: {task.title} (branch: {task.branch}; depends on: {deps}; sub-issue: {sub})"


def parse_line(line: str) -> Task | None:
    match = LINE_RE.match(line)
    if not match:
        return None
    sub = match["sub"].strip()
    return Task(
        id=match["id"],
        title=match["title"].strip(),
        branch=match["branch"].strip(),
        depends_on=_parse_deps(match["deps"]),
        sub_issue=None if sub == "-" else sub,
        done=match.group(1) in ("x", "X"),
    )


def parse_create_arg(text: str) -> Task:
    """Parse one `--task` CLI value (no sub-issue/done fields — both start "-"/unchecked)."""
    match = CREATE_RE.match(text.strip())
    if not match:
        raise SystemExit(
            f"--task {text!r} does not match '<id>: <title> (branch: shared|dedicated:<name>; "
            "depends on: none|<id>,<id>,...)'"
        )
    return Task(
        id=match["id"],
        title=match["title"].strip(),
        branch=match["branch"].strip(),
        depends_on=_parse_deps(match["deps"]),
        sub_issue=None,
        done=False,
    )


def validate_tasks(tasks: list[Task]) -> None:
    """Exit non-zero on a malformed id/branch, a self-dependency or a forward reference.

    Every `depends_on` entry must already be in `seen` (tasks declared earlier in the
    list), so a cycle is impossible by construction — there is no separate graph walk.
    """
    if not tasks:
        raise SystemExit("refusing to write a Task Map with no tasks")
    seen: set[str] = set()
    for task in tasks:
        if not re.fullmatch(ID_RE, task.id):
            raise SystemExit(f"task id {task.id!r} must be alphanumeric/underscore only")
        if task.id in seen:
            raise SystemExit(f"duplicate task id {task.id!r}")
        if task.branch != "shared" and not DEDICATED_RE.match(task.branch):
            raise SystemExit(
                f"task {task.id}: branch must be 'shared' or 'dedicated:<name>', got {task.branch!r}"
            )
        for dep in task.depends_on:
            if dep == task.id:
                raise SystemExit(f"task {task.id}: cannot depend on itself")
            if dep not in seen:
                raise SystemExit(
                    f"task {task.id}: depends on {dep!r}, which is not an earlier-declared task id"
                )
        seen.add(task.id)


def split_for_write(number: str, body: str) -> tuple[str, str]:
    """(head through the point new task lines go, tail from the next boundary).

    Mirrors `set-plan.py`'s `split_plan`. If `## Task Map` already exists, `head` ends at
    its heading and `tail` starts at the next boundary (replacing old content). If it
    doesn't, `head` ends right before `## Open decisions` (where the new heading and its
    content are inserted) and `tail` starts at `## Open decisions` itself. Only
    `set-task-map.py` calls this: it is the sole owner of the whole block's content.
    """
    body = normalize(body)
    if not body.strip():
        raise SystemExit(f"issue #{number}: refusing to write an empty body — gh issue view likely failed")
    if body.count(MARKER) > 1:
        raise SystemExit(f"issue #{number}: expected at most one '## Task Map' heading in the body")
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
    """(head through the heading, every line of the block, the rest) — requires the block to exist.

    Mirrors `open_decisions.split_block`'s shape: `head + "\\n".join(block + tail)` gives
    back the body. Used by `link-task.py`/`check-task.py`/`validate-tasks.py` to find or
    edit one task line without touching the rest of the block.
    """
    body = normalize(body)
    if not body.strip():
        raise SystemExit(f"issue #{number}: refusing to write an empty body — gh issue view likely failed")
    if body.count(MARKER) != 1:
        raise SystemExit(
            f"issue #{number}: expected exactly one '## Task Map' heading in the body — "
            "has sdd-flow-plan's size/split gate actually run for this issue?"
        )
    head, rest = body.split(MARKER)
    lines = rest.split("\n")
    end = next((i for i, line in enumerate(lines) if BLOCK_END_RE.match(line)), len(lines))
    return head + MARKER, lines[:end], lines[end:]


def parse_tasks(number: str, body: str) -> list[Task]:
    """Every task in the body's `## Task Map` block, in declaration order — `[]` if absent."""
    body = normalize(body)
    if MARKER not in body:
        return []
    _, block, _ = split_existing_block(number, body)
    tasks = []
    for line in block:
        if not line.startswith("- ["):
            continue
        task = parse_line(line)
        if task is None:
            raise SystemExit(f"issue #{number}: malformed Task Map line: {line!r}")
        tasks.append(task)
    return tasks


def find_task(number: str, block: list[str], task_id: str) -> tuple[int, Task]:
    """(line index, task) of `task_id` in `block` — exits non-zero if absent or duplicated."""
    found: tuple[int, Task] | None = None
    for i, line in enumerate(block):
        if not line.startswith("- ["):
            continue
        task = parse_line(line)
        if task and task.id == task_id:
            if found is not None:
                raise SystemExit(f"issue #{number}: task {task_id!r} appears twice in the Task Map")
            found = (i, task)
    if found is None:
        raise SystemExit(f"issue #{number}: no task {task_id!r} in the Task Map")
    return found


__all__ = [
    "Task", "normalize", "render_task", "parse_line", "parse_create_arg", "validate_tasks",
    "split_for_write", "split_existing_block", "parse_tasks", "find_task",
]
