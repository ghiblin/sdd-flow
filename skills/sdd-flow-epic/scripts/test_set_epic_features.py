"""Stdlib tests for set-epic-features.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s skills/sdd-flow-epic/scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "set_epic_features", pathlib.Path(__file__).with_name("set-epic-features.py")
)
set_epic_features = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(set_epic_features)

BODY_NO_FEATURES = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Passwordless — auth epic\n"
    "## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
)


class FakeGh:
    """Records every `gh` call; plays GitHub's side of the epic issue plus the
    linked feature issues' own open/closed state."""

    def __init__(self, body=BODY_NO_FEATURES, states=None, corrupt_on_read=False):
        self.body = body
        self.states = dict(states or {})
        self.corrupt_on_read = corrupt_on_read
        self.calls = []
        self.body_reads = 0

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        if args[:2] == ["issue", "view"] and args[-1] == "state":
            issue = args[2]
            return json.dumps({"state": self.states.get(issue, "OPEN")})
        if args[:2] == ["issue", "view"]:
            self.body_reads += 1
            body = self.body
            if self.corrupt_on_read and self.body_reads > 1:
                body = body.replace("—", "â€”")
            return json.dumps({"body": body})
        if args[:2] == ["issue", "edit"]:
            self.body = stdin
            return ""
        raise AssertionError(f"unexpected gh call: {args}")


class SetEpicFeatures(unittest.TestCase):
    def test_given_no_block_then_it_inserts_one_with_live_checkbox_state(self):
        gh = FakeGh(states={"10": "CLOSED", "11": "OPEN"})
        set_epic_features.run_gh = gh
        set_epic_features.set_epic_features(
            1,
            [
                set_epic_features.epic_features.parse_create_arg(
                    "F1: #10 Backend (depends on: none)"
                ),
                set_epic_features.epic_features.parse_create_arg(
                    "F2: #11 Frontend (depends on: F1)"
                ),
            ],
        )
        self.assertIn(
            "## Features\n"
            "- [x] F1: #10 Backend (depends on: none)\n"
            "- [ ] F2: #11 Frontend (depends on: F1)\n"
            "## Open decisions\n",
            gh.body,
        )

    def test_given_an_identical_rewrite_then_it_makes_no_edit_call(self):
        body = (
            "<!-- sdd:begin -->\n"
            "**Intent:** x\n"
            "## Features\n"
            "- [x] F1: #10 Backend (depends on: none)\n"
            "## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
        )
        gh = FakeGh(body=body, states={"10": "CLOSED"})
        set_epic_features.run_gh = gh
        set_epic_features.set_epic_features(
            1, [set_epic_features.epic_features.parse_create_arg("F1: #10 Backend (depends on: none)")]
        )
        self.assertFalse(any(c[0][:2] == ["issue", "edit"] for c in gh.calls))

    def test_given_no_features_then_it_exits_non_zero_before_any_gh_call(self):
        gh = FakeGh()
        set_epic_features.run_gh = gh
        with self.assertRaises(SystemExit):
            set_epic_features.set_epic_features(1, [])
        self.assertEqual(gh.calls, [])

    def test_given_a_forward_reference_then_it_exits_non_zero_before_any_gh_call(self):
        gh = FakeGh()
        set_epic_features.run_gh = gh
        with self.assertRaises(SystemExit):
            set_epic_features.set_epic_features(
                1,
                [
                    set_epic_features.epic_features.parse_create_arg(
                        "F1: #10 A (depends on: F2)"
                    ),
                    set_epic_features.epic_features.parse_create_arg(
                        "F2: #11 B (depends on: none)"
                    ),
                ],
            )
        self.assertEqual(gh.calls, [])

    def test_given_the_read_back_differs_then_it_exits_non_zero(self):
        gh = FakeGh(corrupt_on_read=True)
        set_epic_features.run_gh = gh
        with self.assertRaises(SystemExit):
            set_epic_features.set_epic_features(
                1, [set_epic_features.epic_features.parse_create_arg("F1: #10 A (depends on: none)")]
            )


class Cli(unittest.TestCase):
    def test_main_parses_repeated_feature_flags(self):
        gh = FakeGh(states={"10": "CLOSED"})
        set_epic_features.run_gh = gh
        set_epic_features.main(
            ["1", "--feature", "F1: #10 A (depends on: none)"]
        )
        self.assertIn("- [x] F1: #10 A (depends on: none)", gh.body)


if __name__ == "__main__":
    unittest.main()
