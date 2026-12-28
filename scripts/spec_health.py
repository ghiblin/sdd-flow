#!/usr/bin/env python3
"""Flag a drifted or abandoned living spec file: one whose last commit is much
older than its matching module's source directory's last commit (code moved on,
the spec didn't), or one with only a single commit in its whole history (written
once, never touched again -- a possible "specification theater" signal).

Usage:
  spec_health.py <repo-root> [--rules-glob "*/RULES.md"] [--days 30]

For each file under `docs/specs/**/*.md`, matches it to the module directory
(among those `--rules-glob` names, default `*/RULES.md` -- the same convention
`sdd_flow_config.py`'s `rules_file_glob` uses) whose name best fits the spec
file's own slug, and compares last-commit age. Prints one line per spec file:

  <path>\tcommits=<n>\tspec_age_days=<x>\tmodule=<dir|->\tmodule_age_days=<y|->\tflag=<...>

`flag` is `OK`, or a comma-separated combination of `SINGLE-COMMIT` (only one
commit ever), `NO-HISTORY` (not yet committed), `NO-MODULE-MATCH` (no module dir
name resembles this spec's slug, so drift can't be measured) and `STALE` (the
matched module's source has been touched more recently than the spec by more
than `--days`). A `git` failure for one file prints `GIT-ERROR: <message>` for
that file alone and does not stop the rest of the scan.

Exit 0 always -- this is a signal for a human to look at, not a gate; nothing
here blocks a stage the way `sdd_gate_guard.py`'s build-gate check does.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_RULES_GLOB = "*/RULES.md"
DEFAULT_DAYS = 30
SECONDS_PER_DAY = 86400


def run_git(args: list[str]) -> str:
    """Run `git` with UTF-8 stdout; exit non-zero on failure."""
    result = subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        sys.stderr.write(result.stderr)
        raise SystemExit(f"git {' '.join(args[:2])} failed ({result.returncode})")
    return result.stdout.strip()


def last_commit_epoch(repo_root: Path, path: Path) -> int | None:
    out = run_git(["-C", str(repo_root), "log", "-1", "--format=%ct", "--", str(path)])
    return int(out) if out else None


def commit_count(repo_root: Path, path: Path) -> int:
    out = run_git(["-C", str(repo_root), "log", "--format=%H", "--", str(path)])
    return len([line for line in out.splitlines() if line.strip()])


def module_dirs(repo_root: Path, rules_glob: str) -> list[Path]:
    return sorted({p.parent for p in repo_root.glob(rules_glob)})


def _tokens(name: str) -> set[str]:
    return {t for t in re.split(r"[-_]+", name.lower()) if t}


def match_module(slug: str, dirs: list[Path]) -> Path | None:
    for d in dirs:
        if d.name == slug:
            return d
    slug_tokens = _tokens(slug)
    for d in dirs:
        dir_tokens = _tokens(d.name)
        # Whole-token containment either way, never a raw substring test -- "ai"
        # must not match inside "email-validator" just because "ai" sits inside
        # the letters of "email".
        if dir_tokens and (dir_tokens <= slug_tokens or slug_tokens <= dir_tokens):
            return d
    return None


def age_days(epoch: int, now: float) -> int:
    return int((now - epoch) // SECONDS_PER_DAY)


def check_spec_file(
    repo_root: Path, spec_path: Path, dirs: list[Path], days: int, now: float
) -> str:
    rel = spec_path.relative_to(repo_root)
    commits = commit_count(repo_root, rel)
    flags: list[str] = []

    if commits == 0:
        flags.append("NO-HISTORY")
        return f"{rel}\tcommits=0\tspec_age_days=-\tmodule=-\tmodule_age_days=-\tflag={','.join(flags)}"

    if commits == 1:
        flags.append("SINGLE-COMMIT")

    spec_epoch = last_commit_epoch(repo_root, rel)
    spec_age = age_days(spec_epoch, now) if spec_epoch is not None else None

    module = match_module(spec_path.stem, dirs)
    module_age: int | None = None
    if module is None:
        flags.append("NO-MODULE-MATCH")
    else:
        module_epoch = last_commit_epoch(repo_root, module.relative_to(repo_root))
        if module_epoch is not None:
            module_age = age_days(module_epoch, now)
            if spec_age is not None and spec_age - module_age > days:
                flags.append("STALE")

    if not flags:
        flags.append("OK")

    return (
        f"{rel}\tcommits={commits}\tspec_age_days={spec_age if spec_age is not None else '-'}"
        f"\tmodule={module.relative_to(repo_root) if module else '-'}"
        f"\tmodule_age_days={module_age if module_age is not None else '-'}"
        f"\tflag={','.join(flags)}"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--rules-glob", default=DEFAULT_RULES_GLOB)
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS)
    args = parser.parse_args(argv)

    repo_root = args.repo_root.resolve()
    dirs = module_dirs(repo_root, args.rules_glob)
    now = time.time()
    specs = sorted(repo_root.glob("docs/specs/**/*.md"))
    if not specs:
        print("no spec files found under docs/specs/")
        return
    for spec_path in specs:
        try:
            print(check_spec_file(repo_root, spec_path, dirs, args.days, now))
        except SystemExit as exc:
            rel = spec_path.relative_to(repo_root)
            print(f"{rel}\tGIT-ERROR: {exc.code}")


if __name__ == "__main__":
    main()
