"""Stdlib tests for close-follow-up.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import contextlib
import importlib.util
import io
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "close_follow_up", pathlib.Path(__file__).with_name("close-follow-up.py")
)
close_follow_up = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(close_follow_up)


class FakeGh:
    """Serves one follow-up issue's state and labels, and records the comment/close."""

    def __init__(self, state="OPEN", labels=("sdd:follow-up",), closes=True):
        self.state = state
        self.labels = list(labels)
        self.closes = closes
        self.calls = []

    def __call__(self, args, stdin=None):
        self.calls.append(list(args))
        if args[:2] == ["issue", "view"]:
            return json.dumps({"state": self.state, "labels": [{"name": n} for n in self.labels]})
        if args[:2] == ["issue", "comment"]:
            return ""
        if args[:2] == ["issue", "close"]:
            if self.closes:
                self.state = "CLOSED"
            return ""
        raise AssertionError(f"unexpected gh call: {args}")

    def closed(self):
        return any(c[:2] == ["issue", "close"] for c in self.calls)


class CloseFollowUp(unittest.TestCase):
    def run_script(self, gh, follow_up=42, refined_into=(99,)):
        close_follow_up.run_gh = gh
        return close_follow_up.close_follow_up(follow_up, list(refined_into))

    def test_given_an_open_follow_up_then_it_is_commented_and_closed(self):
        gh = FakeGh()
        message = self.run_script(gh)
        self.assertIn("#42", message)
        self.assertIn("#99", message)
        self.assertIn(["issue", "comment", "42", "--body", "Refined into #99"], gh.calls)
        self.assertIn(["issue", "close", "42", "--reason", "completed"], gh.calls)
        self.assertEqual(gh.state, "CLOSED")

    def test_given_a_split_refine_then_the_comment_lists_every_issue(self):
        gh = FakeGh()
        message = self.run_script(gh, refined_into=(99, 100))
        self.assertIn(["issue", "comment", "42", "--body", "Refined into #99, #100"], gh.calls)
        self.assertIn("#99, #100", message)

    def test_given_no_refined_into_then_nothing_is_called(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, refined_into=())
        self.assertEqual(gh.calls, [])

    def test_comment_is_posted_before_the_close(self):
        gh = FakeGh()
        self.run_script(gh)
        kinds = [c[:2] for c in gh.calls]
        self.assertLess(kinds.index(["issue", "comment"]), kinds.index(["issue", "close"]))

    def test_given_an_already_closed_follow_up_then_it_refuses(self):
        gh = FakeGh(state="CLOSED")
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh)
        self.assertIn("not open", str(ctx.exception.code))
        self.assertFalse(gh.closed())

    def test_given_no_follow_up_label_then_it_refuses(self):
        gh = FakeGh(labels=["sdd:task"])
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh)
        self.assertIn("sdd:follow-up", str(ctx.exception.code))
        self.assertFalse(gh.closed())

    def test_given_the_close_does_not_land_then_it_fails(self):
        gh = FakeGh(closes=False)
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh)
        self.assertIn("OPEN", str(ctx.exception.code))

    def test_main_prints_the_message(self):
        gh = FakeGh()
        close_follow_up.run_gh = gh
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            close_follow_up.main(["42", "--refined-into", "99"])
        self.assertIn("#42", out.getvalue())
        self.assertIn("#99", out.getvalue())


if __name__ == "__main__":
    unittest.main()
