"""Stdlib tests for link-task.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "link_task", pathlib.Path(__file__).with_name("link-task.py")
)
link_task = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(link_task)

BODY = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Add a router — with arrows\n"
    "## Task Map\n"
    "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: -)\n"
    "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)\n"
    "## Open decisions\n"
    "- [ ] _none_\n"
    "<!-- sdd:end -->\n"
)
NO_MAP = BODY.replace(
    "## Task Map\n"
    "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: -)\n"
    "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)\n",
    "",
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


class LinkTask(unittest.TestCase):
    def run_script(self, gh, task_id, child, n=5):
        link_task.run_gh = gh
        link_task.link_task(n, task_id, child)

    def test_given_an_unlinked_task_then_the_sub_issue_is_filled_in(self):
        gh = FakeGh()
        self.run_script(gh, "T1", 42)
        self.assertIn(
            "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: #42)", gh.body
        )

    def test_given_the_same_sub_issue_again_then_it_is_a_no_op(self):
        gh = FakeGh()
        self.run_script(gh, "T1", 42)
        self.run_script(gh, "T1", 42)
        self.assertEqual(len(edits_of(gh)), 1)

    def test_given_a_different_sub_issue_then_it_refuses(self):
        gh = FakeGh()
        self.run_script(gh, "T1", 42)
        with self.assertRaises(SystemExit):
            self.run_script(gh, "T1", 99)
        self.assertEqual(len(edits_of(gh)), 1)

    def test_given_an_unknown_task_id_then_it_refuses(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, "T9", 1)
        self.assertEqual(edits_of(gh), [])

    def test_given_no_task_map_then_it_refuses(self):
        gh = FakeGh(body=NO_MAP)
        with self.assertRaises(SystemExit):
            self.run_script(gh, "T1", 1)
        self.assertEqual(edits_of(gh), [])

    def test_only_the_named_task_line_changes(self):
        gh = FakeGh()
        self.run_script(gh, "T2", 7)
        self.assertIn("- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: -)", gh.body)
        self.assertIn(
            "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: #7)",
            gh.body,
        )

    def test_given_the_read_back_differs_then_it_exits_non_zero(self):
        gh = FakeGh(corrupt_on_read=True)
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh, "T1", 1)
        self.assertNotEqual(ctx.exception.code, 0)

    def test_main_takes_issue_task_and_sub_issue(self):
        gh = FakeGh()
        link_task.run_gh = gh
        link_task.main(["5", "--task", "T1", "--sub-issue", "3"])
        self.assertIn("sub-issue: #3", gh.body)


if __name__ == "__main__":
    unittest.main()
