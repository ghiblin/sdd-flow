#!/usr/bin/env python3
"""Check a drafted spec section's *formal* layer: EARS-form Criteria bullets, no
weasel words, an `Out of scope:` line -- the mechanical checks a linter can make
before any reviewer subagent is dispatched to judge the *semantic* layer (whether
the section describes the right behaviour, which only a human settles).

Usage:
  spec_lint.py <spec-file> --heading "<Concept name>" [--done "<bullet text>" ...]
  spec_lint.py <spec-file> [--done "<bullet text>" ...]   # no heading: lint the
                                                           # whole file as one section

Prints one `FAIL:` line per formal violation and exits non-zero if any is found:
  - no `Out of scope:` line in the section
  - no `Criteria:` block in the section
  - a `Criteria:` bullet that isn't `When|While|Where|If ..., ... shall ... .`
    followed by exactly one `[scenario: ...]`/`[test: ...]`/`[criteria: ...]` tag
  - a banned ambiguous/weasel word or phrase outside a backtick code span

Also prints `WARN:` lines (non-blocking -- a heuristic, not a semantic judgement):
  - a `--done` bullet that shares no significant word with any Criteria bullet,
    suggesting that done-criterion may not actually be covered

Exit 0 with no FAIL lines means the formal layer is clean; it says nothing about
whether the section describes the right behaviour -- that's still Spec review's job.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

HEADING_RE_TEMPLATE = r"^## {heading}\s*$"
NEXT_HEADING_RE = re.compile(r"^## .+$")

CRITERIA_HEADING_RE = re.compile(r"^\*\*Criteria:\*\*\s*$")
OUT_OF_SCOPE_RE = re.compile(r"^\*\*Out of scope:\*\*\s*\S")  # must carry a value, even just "none"

CRITERIA_BULLET_RE = re.compile(
    r"^- (When|While|Where|If)\b.*\bshall\b.*\.\s*\[(scenario|test|criteria):\s*[^\[\]]+\]$"
)

# EARS forbids these: they're exactly the words that let an agent (or a human
# reviewer) read a requirement two different ways. "should"/"may"/"could"/"might"
# mirror MUSUBI's own EARS enforcement; the rest are the classic "weasel word" set.
WEASEL_WORDS = [
    "should", "could", "might", "may", "would",
    "appropriate", "intuitive", "user-friendly", "robust", "efficient",
    "as needed", "and so on", "etc.", "tbd", "to be determined",
    "we'll decide during implementation", "we will decide during implementation",
]

# Words too short or too common to carry meaning in the --done coverage heuristic.
_STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "is", "are",
    "with", "that", "this", "it", "its", "as", "be", "by", "at", "from", "when",
    "while", "where", "if", "shall", "none", "not", "but", "can", "did", "does",
    "out", "via", "per", "has", "was", "were", "any", "all", "one", "two", "may",
}


def strip_code_spans(text: str) -> str:
    """`text` with every backtick-delimited code span removed, so a weasel word
    inside a quoted literal or path never triggers a false positive."""
    return re.sub(r"`[^`]*`", "", text)


def extract_section(text: str, heading: str | None) -> str:
    """The section under `## <heading>` up to the next `## ` heading or EOF.
    With `heading` None, the whole text is the section (a Tier-1-shaped file
    with no topic headings of its own)."""
    lines = text.replace("\r\n", "\n").split("\n")
    if heading is None:
        return "\n".join(lines)
    start_re = re.compile(HEADING_RE_TEMPLATE.format(heading=re.escape(heading)))
    start = next((i for i, line in enumerate(lines) if start_re.match(line)), None)
    if start is None:
        raise SystemExit(f"no '## {heading}' heading found")
    end = next(
        (i for i in range(start + 1, len(lines)) if NEXT_HEADING_RE.match(lines[i])),
        len(lines),
    )
    return "\n".join(lines[start:end])


def find_bullets(section_lines: list[str], heading_re: re.Pattern[str]) -> list[str] | None:
    """The `- ` bullets right under a `**<Label>:**` heading line, or None if the
    heading itself isn't present. Blank lines inside the block are skipped; the
    block ends at the first non-blank line that isn't a bullet."""
    start = next((i for i, line in enumerate(section_lines) if heading_re.match(line)), None)
    if start is None:
        return None
    bullets: list[str] = []
    for line in section_lines[start + 1 :]:
        if line.strip() == "":
            continue
        if line.startswith("- "):
            bullets.append(line)
            continue
        break
    return bullets


def significant_words(text: str) -> set[str]:
    # 3+ letters total (not 4+): a short but meaningful token like "api"/"sql"/
    # "url" should still count toward the --done/Criteria coverage heuristic;
    # the expanded _STOPWORDS set above absorbs the extra short common words
    # that would otherwise add back in at this lower threshold.
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", text.lower())
    return {w for w in words if w not in _STOPWORDS}


def lint(text: str, heading: str | None, done: list[str]) -> tuple[list[str], list[str]]:
    """Returns `(fails, warns)`, each a list of printable message strings."""
    section = extract_section(text, heading)
    lines = section.split("\n")
    fails: list[str] = []
    warns: list[str] = []

    if not any(OUT_OF_SCOPE_RE.match(line) for line in lines):
        fails.append("no 'Out of scope:' line with a value in the section (write 'none' if there isn't one)")

    criteria = find_bullets(lines, CRITERIA_HEADING_RE)
    if criteria is None:
        fails.append("no 'Criteria:' block in the section")
        criteria = []
    for bullet in criteria:
        if not CRITERIA_BULLET_RE.match(bullet):
            fails.append(
                f"Criteria bullet is not EARS form with exactly one tag: {bullet!r}"
            )

    clean_section = strip_code_spans(section)
    for word in WEASEL_WORDS:
        pattern = re.compile(r"\b" + re.escape(word) + r"\b", re.IGNORECASE)
        if pattern.search(clean_section):
            fails.append(f"banned ambiguous word/phrase found: {word!r}")

    criteria_words = [significant_words(b) for b in criteria]
    for bullet in done:
        words = significant_words(bullet)
        if words and not any(words & cw for cw in criteria_words):
            warns.append(
                f"Definition-of-done bullet has no apparent Criteria coverage: {bullet!r}"
            )

    return fails, warns


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("spec_file", type=Path)
    parser.add_argument("--heading", default=None)
    parser.add_argument("--done", action="append", default=[])
    args = parser.parse_args(argv)

    text = args.spec_file.read_text(encoding="utf-8")
    fails, warns = lint(text, args.heading, args.done)

    for warn in warns:
        print(f"WARN: {warn}")
    for fail in fails:
        print(f"FAIL: {fail}", file=sys.stderr)

    if fails:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
