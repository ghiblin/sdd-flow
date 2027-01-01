"""Stdlib tests for epic_features.py (pure parsing/rendering, no I/O).

Run: python3 -m unittest discover -s skills/sdd-flow-epic/scripts -v
"""
import importlib.util
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "epic_features", pathlib.Path(__file__).with_name("epic_features.py")
)
epic_features = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(epic_features)

HEAD = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Passwordless auth epic\n"
    "**Stage:** planning\n"
    "## Data model\n"
    "- Session (new)\n"
)
DECISIONS = "## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
NO_FEATURES = HEAD + DECISIONS
WITH_FEATURES = (
    HEAD
    + "## Features\n"
    + "- [ ] F1: #10 Backend auth service (depends on: none)\n"
    + "- [ ] F2: #11 Frontend login form (depends on: F1)\n"
    + DECISIONS
)


class ParseLine(unittest.TestCase):
    def test_given_a_well_formed_line_then_every_field_is_read(self):
        feature = epic_features.parse_line(
            "- [ ] F1: #10 Backend auth service (depends on: none)"
        )
        self.assertEqual(feature.id, "F1")
        self.assertEqual(feature.issue, "10")
        self.assertEqual(feature.title, "Backend auth service")
        self.assertEqual(feature.depends_on, ())
        self.assertFalse(feature.done)

    def test_given_a_checked_line_with_deps_then_it_parses_done(self):
        feature = epic_features.parse_line(
            "- [x] F2: #11 Frontend login form (depends on: F1,F3)"
        )
        self.assertTrue(feature.done)
        self.assertEqual(feature.depends_on, ("F1", "F3"))

    def test_given_an_uppercase_box_then_it_still_counts_as_done(self):
        feature = epic_features.parse_line("- [X] F1: #1 A (depends on: none)")
        self.assertTrue(feature.done)

    def test_given_a_malformed_line_then_it_returns_none(self):
        self.assertIsNone(epic_features.parse_line("- [ ] not a features line"))

    def test_render_round_trips_through_parse(self):
        original = "- [x] F1: #9 A (depends on: F0)"
        feature = epic_features.parse_line(original)
        self.assertEqual(epic_features.render_feature(feature), original)


class ParseCreateArg(unittest.TestCase):
    def test_given_the_compact_cli_form_then_it_parses_unchecked(self):
        feature = epic_features.parse_create_arg("F1: #10 Backend (depends on: none)")
        self.assertEqual(feature.id, "F1")
        self.assertEqual(feature.issue, "10")
        self.assertFalse(feature.done)

    def test_given_a_malformed_arg_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.parse_create_arg("garbage")


class ValidateFeatures(unittest.TestCase):
    def test_given_no_features_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([])

    def test_given_valid_features_then_it_does_not_raise(self):
        epic_features.validate_features([
            epic_features.parse_create_arg("F1: #10 A (depends on: none)"),
            epic_features.parse_create_arg("F2: #11 B (depends on: F1)"),
        ])

    def test_given_a_self_dependency_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([
                epic_features.parse_create_arg("F1: #10 A (depends on: F1)"),
            ])

    def test_given_a_forward_reference_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([
                epic_features.parse_create_arg("F1: #10 A (depends on: F2)"),
                epic_features.parse_create_arg("F2: #11 B (depends on: none)"),
            ])

    def test_given_a_duplicate_id_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([
                epic_features.parse_create_arg("F1: #10 A (depends on: none)"),
                epic_features.parse_create_arg("F1: #11 B (depends on: none)"),
            ])

    def test_given_a_duplicate_issue_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([
                epic_features.parse_create_arg("F1: #10 A (depends on: none)"),
                epic_features.parse_create_arg("F2: #10 B (depends on: F1)"),
            ])

    def test_given_a_non_numeric_issue_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.validate_features([
                epic_features.parse_create_arg("F1: #x A (depends on: none)"),
            ])


class SplitForWrite(unittest.TestCase):
    def test_given_no_features_block_then_it_inserts_before_open_decisions(self):
        head, tail = epic_features.split_for_write("1", NO_FEATURES)
        self.assertTrue(head.endswith("## Features\n"))
        self.assertTrue(tail.startswith("## Open decisions\n"))

    def test_given_an_existing_block_then_it_replaces_it(self):
        head, tail = epic_features.split_for_write("1", WITH_FEATURES)
        self.assertTrue(head.endswith("## Features\n"))
        self.assertTrue(tail.startswith("## Open decisions\n"))

    def test_given_an_empty_body_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.split_for_write("1", "   ")

    def test_given_two_features_headings_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            epic_features.split_for_write("1", WITH_FEATURES + "## Features\n")


class ParseFeatures(unittest.TestCase):
    def test_given_no_block_then_it_returns_empty(self):
        self.assertEqual(epic_features.parse_features("1", NO_FEATURES), [])

    def test_given_a_block_then_it_parses_every_line_in_order(self):
        features = epic_features.parse_features("1", WITH_FEATURES)
        self.assertEqual([f.id for f in features], ["F1", "F2"])
        self.assertEqual(features[1].depends_on, ("F1",))

    def test_given_a_malformed_line_in_the_block_then_it_exits_non_zero(self):
        bad = WITH_FEATURES.replace(
            "- [ ] F1: #10 Backend auth service (depends on: none)\n", "- [ ] garbage\n"
        )
        with self.assertRaises(SystemExit):
            epic_features.parse_features("1", bad)


if __name__ == "__main__":
    unittest.main()
