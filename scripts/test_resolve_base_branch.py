"""Stdlib tests for resolve-base-branch.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "resolve_base_branch", pathlib.Path(__file__).with_name("resolve-base-branch.py")
)
resolve_base_branch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(resolve_base_branch)


class FakeGh:
    def __init__(self, bodies):
        self.bodies = dict(bodies)  # issue number (str) -> body
        self.calls = []

    def __call__(self, args):
        self.calls.append(list(args))
        if args[:2] == ["issue", "view"]:
            number = args[2]
            return json.dumps({"body": self.bodies[number]})
        raise AssertionError(f"unexpected gh call: {args}")


class ResolveBaseBranch(unittest.TestCase):
    def test_given_no_epic_then_it_prints_main(self):
        gh = FakeGh({"11": "**Branch:** sdd/11-x\n**Epic:** _none_\n"})
        resolve_base_branch.run_gh = gh
        self.assertEqual(resolve_base_branch.resolve_base_branch(11), "main")
        self.assertEqual(len(gh.calls), 1)  # never reads a second issue

    def test_given_a_linked_epic_then_it_prints_the_epics_branch(self):
        gh = FakeGh({
            "11": "**Branch:** sdd/11-x\n**Epic:** #7\n",
            "7": "**Branch:** sdd/epic-7-passwordless-auth\n",
        })
        resolve_base_branch.run_gh = gh
        self.assertEqual(
            resolve_base_branch.resolve_base_branch(11), "sdd/epic-7-passwordless-auth"
        )

    def test_given_no_epic_line_then_it_exits_non_zero(self):
        gh = FakeGh({"11": "**Branch:** sdd/11-x\n"})
        resolve_base_branch.run_gh = gh
        with self.assertRaises(SystemExit):
            resolve_base_branch.resolve_base_branch(11)

    def test_given_a_malformed_epic_line_then_it_exits_non_zero(self):
        gh = FakeGh({"11": "**Epic:** not-a-number\n"})
        resolve_base_branch.run_gh = gh
        with self.assertRaises(SystemExit):
            resolve_base_branch.resolve_base_branch(11)

    def test_given_the_epic_has_no_branch_line_then_it_exits_non_zero(self):
        gh = FakeGh({"11": "**Epic:** #7\n", "7": "no branch line here\n"})
        resolve_base_branch.run_gh = gh
        with self.assertRaises(SystemExit):
            resolve_base_branch.resolve_base_branch(11)


class Cli(unittest.TestCase):
    def test_main_prints_the_branch(self):
        gh = FakeGh({"11": "**Epic:** _none_\n"})
        resolve_base_branch.run_gh = gh
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            resolve_base_branch.main(["11"])
        self.assertEqual(out.getvalue().strip(), "main")

    def test_main_requires_exactly_one_argument(self):
        with self.assertRaises(SystemExit):
            resolve_base_branch.main([])


if __name__ == "__main__":
    unittest.main()
