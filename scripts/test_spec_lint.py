"""Stdlib tests for spec_lint.py; no subprocess, no network.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "spec_lint", pathlib.Path(__file__).with_name("spec_lint.py")
)
spec_lint = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_lint)

GOOD_SECTION = """## Router

**Goal:** Dispatch a request to the right handler.

**Architecture:** One function, called from the entrypoint.

**Out of scope:** Retries.

**Criteria:**
- When a request names a known route, the router shall call that route's handler. [scenario: features/router.feature: Known route]
- If a request names an unknown route, the router shall return a 404. [test: tests/router_test.py::test_unknown_route]

**Decisions:**
- Routes are matched by exact string, not regex.
"""


class ExtractSection(unittest.TestCase):
    def test_given_a_heading_then_only_that_sections_lines_are_returned(self):
        text = "intro\n" + GOOD_SECTION + "\n## Other\nunrelated\n"
        section = spec_lint.extract_section(text, "Router")
        self.assertIn("**Goal:**", section)
        self.assertNotIn("unrelated", section)

    def test_given_no_heading_then_the_whole_text_is_the_section(self):
        section = spec_lint.extract_section(GOOD_SECTION, None)
        self.assertEqual(section, GOOD_SECTION.replace("\r\n", "\n"))

    def test_given_a_missing_heading_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            spec_lint.extract_section(GOOD_SECTION, "Nope")


class Lint(unittest.TestCase):
    def test_given_a_clean_section_then_no_fails_or_warns(self):
        fails, warns = spec_lint.lint(GOOD_SECTION, "Router", [])
        self.assertEqual(fails, [])
        self.assertEqual(warns, [])

    def test_given_no_out_of_scope_line_then_it_fails(self):
        section = GOOD_SECTION.replace("**Out of scope:** Retries.\n\n", "")
        fails, _ = spec_lint.lint(section, "Router", [])
        self.assertTrue(any("Out of scope" in f for f in fails))

    def test_given_an_out_of_scope_line_with_no_value_then_it_fails(self):
        section = GOOD_SECTION.replace("**Out of scope:** Retries.", "**Out of scope:**")
        fails, _ = spec_lint.lint(section, "Router", [])
        self.assertTrue(any("Out of scope" in f for f in fails))

    def test_given_an_out_of_scope_line_with_none_then_it_does_not_fail(self):
        section = GOOD_SECTION.replace("**Out of scope:** Retries.", "**Out of scope:** none")
        fails, _ = spec_lint.lint(section, "Router", [])
        self.assertEqual(fails, [])

    def test_given_no_criteria_block_then_it_fails(self):
        section = GOOD_SECTION.split("**Criteria:**")[0] + "**Decisions:**\n- x\n"
        fails, _ = spec_lint.lint(section, "Router", [])
        self.assertTrue(any("Criteria" in f for f in fails))

    def test_given_a_bullet_missing_shall_then_it_fails(self):
        bad = GOOD_SECTION.replace(
            "the router shall call that route's handler.",
            "the router calls that route's handler.",
        )
        fails, _ = spec_lint.lint(bad, "Router", [])
        self.assertTrue(any("EARS form" in f for f in fails))

    def test_given_a_bullet_with_two_tags_then_it_fails(self):
        bad = GOOD_SECTION.replace(
            "[scenario: features/router.feature: Known route]",
            "[scenario: features/router.feature: Known route] [test: x::y]",
        )
        fails, _ = spec_lint.lint(bad, "Router", [])
        self.assertTrue(any("EARS form" in f for f in fails))

    def test_given_a_weasel_word_then_it_fails_only_for_that_word(self):
        bad = GOOD_SECTION.replace(
            "**Architecture:** One function, called from the entrypoint.",
            "**Architecture:** One function; it should be done well.",
        )
        fails, _ = spec_lint.lint(bad, "Router", [])
        self.assertEqual(fails, ["banned ambiguous word/phrase found: 'should'"])

    def test_given_a_weasel_word_inside_a_code_span_then_it_does_not_fail(self):
        bad = GOOD_SECTION.replace(
            "**Architecture:** One function, called from the entrypoint.",
            "**Architecture:** calls `router.should_retry()`.",
        )
        fails, _ = spec_lint.lint(bad, "Router", [])
        self.assertEqual(fails, [])

    def test_given_an_uncovered_done_bullet_then_it_warns_not_fails(self):
        fails, warns = spec_lint.lint(
            GOOD_SECTION, "Router", ["The audit trail is exported nightly"]
        )
        self.assertEqual(fails, [])
        self.assertTrue(any("exported nightly" in w for w in warns))

    def test_given_a_covered_done_bullet_then_no_warn(self):
        fails, warns = spec_lint.lint(
            GOOD_SECTION, "Router", ["An unknown route returns a 404"]
        )
        self.assertEqual(fails, [])
        self.assertEqual(warns, [])

    def test_given_a_done_bullet_covered_only_by_a_short_acronym_then_no_warn(self):
        # "api" is 3 letters -- the coverage heuristic must still count it, not
        # filter it out the way a 4+-letter-only threshold would.
        section = GOOD_SECTION.replace(
            "the router shall call that route's handler.",
            "the router shall call that route's API handler.",
        )
        fails, warns = spec_lint.lint(
            section, "Router", ["The API handler is invoked for a known route"]
        )
        self.assertEqual(fails, [])
        self.assertEqual(warns, [])


if __name__ == "__main__":
    unittest.main()
