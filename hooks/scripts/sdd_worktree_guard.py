#!/usr/bin/env python3
"""PreToolUse hook for `sdd-flow-stage`, `sdd-flow-implementer` and
`sdd-flow-spec-writer`: deny a local file write whose effective location is
the project's main checkout rather than the feature's own git worktree.

Declared in the frontmatter of those three agent definitions (never in
`.claude/settings.json`), because only per-feature stage subagents are
confined to a worktree — the `sdd-flow` orchestrator itself legitimately runs
read-only `gh`/`git` commands against the main checkout, and never gets this
hook.

"The main checkout" is identified by git itself, not by a remembered path: a
candidate directory is the main checkout exactly when its `--git-common-dir`
equals the hook input's own `cwd`'s `--git-common-dir` (the same repository)
*and* its `--absolute-git-dir` equals that same common dir (it is the
repository's own first checkout, not one of its linked worktrees — a linked
worktree's git-dir is `<main>/.git/worktrees/<name>`, which differs from the
shared common dir). This needs no prior knowledge of "the" feature worktree's
path: *any* linked worktree of the same repository is allowed, and so is a
path outside the repository entirely (a scratch or temp file) — only the one
shared main checkout is denied.

The hook denies:

- an `Edit`, `MultiEdit`, `Write` or `NotebookEdit` call whose path resolves
  into the main checkout;
- a Bash command with a write-ish operand (a redirect target; an operand of
  `tee`/`rm`/`mv`/`touch`/`truncate`/`cp`/`ln`/`rmdir`/`mkdir`/`install`/
  `rsync`; `dd`'s `of=`; an operand of `sed`/`gsed`/`perl` run with an
  in-place flag) that resolves there, with the same `cd`/`pushd`/`popd`, pipe,
  subshell, wrapper (`env`/`sudo`/`nice`/`timeout`/`stdbuf`) and heredoc
  handling that `sdd_gate_guard.py`/`sdd_feature_guard.py`'s shared shell
  reader already gives those two hooks. Unlike `sdd_feature_guard.py`, which
  pins down exactly which operand a command *writes* (so it never flags a
  `cp`'s read-only source), this hook is deliberately coarser: *any* operand
  of a write-ish command counts, including a source `mv`/`cp` reads from,
  because the point here is that the command touches the main checkout at
  all, not only that it writes there.

Like `sdd_feature_guard.py`, this guards against an honest mistake (a
dropped `cd` into the worktree, or a relative path handed to the write
tools), not a determined bypass: a write that a script, `python -c`, `git
apply` or similar makes from inside its own process is out of its reach —
and `git`/`gh` themselves are never flagged, since a plain git/gh subcommand
(including `git worktree add`, which must run from the main checkout to
create the worktree in the first place) is not one of the write-ish commands
this hook tracks. When the main checkout cannot be determined at all (the
hook's own `cwd` is not inside a git repository), the hook allows everything
— there is nothing it can protect.

On a denial the hook prints a `permissionDecision: deny` JSON object;
otherwise it prints nothing.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

GATE_GUARD = Path(__file__).resolve().with_name("sdd_gate_guard.py")
FEATURE_GUARD = Path(__file__).resolve().with_name("sdd_feature_guard.py")
FILE_TOOLS = {"Edit": "file_path", "MultiEdit": "file_path", "Write": "file_path", "NotebookEdit": "notebook_path"}
MAX_NESTING = 5


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shell = _load(GATE_GUARD, "sdd_gate_guard")
fg = _load(FEATURE_GUARD, "sdd_feature_guard")

REASON = (
    "This would touch the main checkout ({path}), not the feature's own worktree. Run it "
    "from the worktree instead: prefix the Bash command with `cd <worktree> &&` (or use "
    "`git -C <worktree> ...`), and pass Edit/Write/NotebookEdit an absolute path under the "
    "worktree."
)

UNKNOWN_REASON = (
    "A `popd` or `pushd +N` with no earlier `pushd` in this command, or a `cd -` with no "
    "earlier `cd` in it, moves to a directory the hook cannot see, so a write after it in "
    "the same command might land in the main checkout. Run the write in a separate command, "
    "explicitly `cd`'d into the worktree."
)


def _nearest_existing(path: str) -> str:
    probe = path
    while probe and not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return probe
        probe = parent
    return probe or path


@functools.lru_cache(maxsize=256)
def _git_dir(path: str) -> str | None:
    """The absolute, symlink-resolved `--git-dir` of the repository that contains `path`,
    or None. `--absolute-git-dir` itself resolves symlinks, so `_common_dir` below must
    match that with an explicit `realpath` — otherwise a path reached through a symlinked
    ancestor (e.g. macOS's `/var` -> `/private/var`) would never compare equal to it."""
    probe = _nearest_existing(path)
    try:
        result = subprocess.run(
            ["git", "-C", probe, "rev-parse", "--absolute-git-dir"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return os.path.realpath(result.stdout.strip())


@functools.lru_cache(maxsize=256)
def _common_dir(path: str) -> str | None:
    """The absolute, symlink-resolved `--git-common-dir` of the repository that contains
    `path`, or None."""
    probe = _nearest_existing(path)
    try:
        result = subprocess.run(
            ["git", "-C", probe, "rev-parse", "--git-common-dir"],
            capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    common = result.stdout.strip()
    return os.path.realpath(common if os.path.isabs(common) else os.path.join(probe, common))


def _is_main_checkout(path: str, main_common: str) -> bool:
    """`path` resolves inside the one main checkout whose common dir is `main_common`."""
    common = _common_dir(path)
    if common is None or common != main_common:
        return False
    git_dir = _git_dir(path)
    return git_dir is not None and git_dir == common


def _full(path: str, cwd: str) -> str:
    return os.path.normpath(path if os.path.isabs(path) else os.path.join(cwd, os.path.expanduser(path)))


def _write_targets(tokens: list[str], cwd: str, start: tuple[int, list[str], str | None]) -> list[str]:
    """Every operand of a write-ish simple command in `tokens`, unresolved (the caller
    resolves each against the command's effective directory). Deliberately includes a
    read-only operand (an `mv`/`cp` source) alongside the written one — see module docstring."""
    targets: list[str] = []
    for i, tok in enumerate(tokens[:-1]):
        dup = tok.endswith("&") and fg.FD_TARGET.fullmatch(tokens[i + 1]) is not None
        if fg._redirect(tok) and not dup and not tokens[i + 1].startswith("/dev/"):
            targets.append(tokens[i + 1])
    lead, _scripts, chdir = start
    if lead >= len(tokens):
        return targets
    cwd = fg._moved_to(chdir, cwd)
    name = shell._name(tokens[lead])
    args = tokens[lead + 1 :]
    if name == "dd":
        out = next((a[3:] for a in args if a.startswith("of=")), None)
        if out:
            targets.append(out)
        return targets
    operands = [path for a in args if not a.startswith("-") for path in fg._expand(a, cwd)]
    if name in fg.WRITE_COMMANDS or (name in fg.VALUE_LETTERS and any(fg._in_place(a, name) for a in args)):
        targets.extend(operands)
    return targets


def _decide_scripts(scripts: list[str], level: int, cwd: str, main_common: str) -> str | None:
    if level >= MAX_NESTING:
        return None
    for script in scripts:
        reason = _decide_command(script, level + 1, cwd, main_common)
        if reason:
            return reason
    return None


def _decide_command(command: str, level: int = 0, cwd: str = ".", main_common: str | None = None) -> str | None:
    if main_common is None:
        return None
    text, heredocs = shell._split_heredocs(command)
    try:
        segments = shell._segments(text)
    except ValueError:
        segments = [shell.Segment(text.split(), False, False)]
    heredoc_scripts: list[str] = []
    for heredoc in heredocs:
        heredoc_scripts.extend(shell._heredoc_scripts(heredoc))
    piped = bool(fg.PIPE.search(text))
    cwds = [cwd]
    visited = [cwd]
    pushed = 0
    unknown = False
    for segment in segments:
        tokens = segment.tokens
        start = fg._command_start(tokens)
        lead, split_scripts, chdir = start
        may_write = fg._may_write(tokens, start)
        if unknown and may_write:
            return UNKNOWN_REASON
        inner = split_scripts + shell._inner_scripts(tokens)
        if chdir:
            visited = list(dict.fromkeys(visited + [fg._moved_to(chdir, here) for here in cwds]))
        for here in cwds:
            effective = fg._moved_to(chdir, here)
            if may_write:
                for target in _write_targets(tokens, here, start):
                    full = _full(target, effective)
                    if _is_main_checkout(full, main_common):
                        return REASON.format(path=full)
            for where in dict.fromkeys([here, effective]):
                reason = _decide_scripts(inner, level, where, main_common)
                if reason:
                    return reason
        name = shell._name(tokens[lead]) if lead < len(tokens) else ""
        if name in ("cd", "pushd", "popd") and not segment.background:
            args = tokens[lead + 1 :]
            if args[:1] == ["--"]:
                args = args[1:]
            rotate = any(fg.STACK_INDEX.fullmatch(a) for a in args)
            dirs = [a for a in args if not a.startswith("-") and not fg.STACK_INDEX.fullmatch(a)]
            if name != "cd" and "-n" in args:
                pass  # `pushd -n` and `popd -n` change only the stack, not the directory
            elif name == "popd" or args == ["-"] or name == "pushd" and (rotate or not dirs):
                known = pushed > 0 if name != "cd" else len(visited) > 1
                if not known:
                    unknown = True
                cwds = list(dict.fromkeys(cwds + visited))
                if name == "popd" and pushed:
                    pushed -= 1
            elif len(dirs) == 1 and not shell._dynamic(dirs[0]):
                moved = [_full(dirs[0], here) for here in cwds]
                adds = piped or segment.nested
                cwds = list(dict.fromkeys(cwds + moved)) if adds else list(dict.fromkeys(moved))
                visited = list(dict.fromkeys(visited + moved))
                if name == "pushd":
                    pushed += 1
    for here in visited:
        reason = _decide_scripts(heredoc_scripts, level, here, main_common)
        if reason:
            return reason
    return None


def decide(data: dict) -> str | None:
    """The deny reason for this tool call, or None to allow it."""
    _git_dir.cache_clear()
    _common_dir.cache_clear()
    name = data.get("tool_name")
    tool_input = data.get("tool_input") or {}
    cwd = str(data.get("cwd") or os.getcwd())
    main_common = _common_dir(cwd)
    if main_common is None:
        return None
    if name in FILE_TOOLS:
        path = str(tool_input.get(FILE_TOOLS[name], ""))
        full = _full(path, cwd)
        return REASON.format(path=full) if _is_main_checkout(full, main_common) else None
    if name == "Bash":
        return _decide_command(str(tool_input.get("command", "")), cwd=cwd, main_common=main_common)
    return None


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return
    reason = decide(data) if isinstance(data, dict) else None
    if reason:
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": "deny",
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
