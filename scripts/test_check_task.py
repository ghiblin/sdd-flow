"""Stdlib tests for check-task.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "check_task", pathlib.Path(__file__).with_name("check-task.py")
)
check_task = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_task)

BODY = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Add a router — with arrows\n"
    "## Task Map\n"
    "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: #42)\n"
    "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)\n"
    "## Open decisions\n"
    "- [ ] _none_\n"
    "<!-- sdd:end -->\n"
)


class FakeGh:
    def __init__(self, body=BODY, corrupt_on_read=False):
        self.body = body
        self.corrupt_on_read = corrupt_on_read
        self.calls = []
        self.reads = 0

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        if args[:2] == ["issue", "view"]:
            self.reads += 1
            body = self.body
            if self.corrupt_on_read and self.reads > 1:
                body = body.replace("—", "â€”")
            return json.dumps({"body": body})
        if args[:2] == ["issue", "edit"]:
            self.body = stdin
            return ""
        raise AssertionError(f"unexpected gh call: {args}")


def edits_of(gh):
    return [a for a, _ in gh.calls if a[:2] == ["issue", "edit"]]


class CheckTask(unittest.TestCase):
    def run_script(self, gh, task_id, n=5):
        check_task.run_gh = gh
        check_task.check_task(n, task_id)

    def test_given_a_linked_task_then_its_box_is_checked(self):
        gh = FakeGh()
        self.run_script(gh, "T1")
        self.assertIn(
            "- [x] T1: Backend (branch: shared; depends on: none; sub-issue: #42)", gh.body
        )

    def test_given_an_already_checked_task_then_it_is_a_no_op(self):
        gh = FakeGh()
        self.run_script(gh, "T1")
        self.run_script(gh, "T1")
        self.assertEqual(len(edits_of(gh)), 1)

    def test_given_an_unlinked_task_then_it_refuses(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, "T2")
        self.assertEqual(edits_of(gh), [])

    def test_given_an_unknown_task_id_then_it_refuses(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, "T9")
        self.assertEqual(edits_of(gh), [])

    def test_only_the_named_task_line_changes(self):
        gh = FakeGh()
        self.run_script(gh, "T1")
        self.assertIn(
            "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)",
            gh.body,
        )

    def test_given_the_read_back_differs_then_it_exits_non_zero(self):
        gh = FakeGh(corrupt_on_read=True)
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh, "T1")
        self.assertNotEqual(ctx.exception.code, 0)

    def test_main_takes_issue_and_task(self):
        gh = FakeGh()
        check_task.run_gh = gh
        check_task.main(["5", "--task", "T1"])
        self.assertIn("- [x] T1:", gh.body)


if __name__ == "__main__":
    unittest.main()
