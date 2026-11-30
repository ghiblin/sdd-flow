"""Stdlib tests for set-task-map.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "set_task_map", pathlib.Path(__file__).with_name("set-task-map.py")
)
set_task_map = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(set_task_map)
task_map = set_task_map.task_map

BODY_NO_MAP = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Add a router\n"
    "## Plan\n"
    "Some approach.\n"
    "## Open decisions\n"
    "- [ ] _none_\n"
    "<!-- sdd:end -->\n"
)
BODY_WITH_MAP = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Add a router\n"
    "## Plan\n"
    "Some approach.\n"
    "## Task Map\n"
    "- [ ] T1: Old task (branch: shared; depends on: none; sub-issue: -)\n"
    "## Open decisions\n"
    "- [ ] _none_\n"
    "<!-- sdd:end -->\n"
)


class FakeGh:
    def __init__(self, body=BODY_NO_MAP, corrupt_on_read=False):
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


class SetTaskMap(unittest.TestCase):
    def run_script(self, gh, tasks, n=5):
        set_task_map.run_gh = gh
        set_task_map.set_task_map(n, [task_map.parse_create_arg(t) for t in tasks])

    def test_given_no_existing_task_map_then_it_is_inserted_before_open_decisions(self):
        gh = FakeGh()
        self.run_script(gh, ["T1: Backend API (branch: shared; depends on: none)"])
        self.assertIn(
            "## Task Map\n- [ ] T1: Backend API (branch: shared; depends on: none; sub-issue: -)\n"
            "## Open decisions",
            gh.body,
        )

    def test_given_an_existing_task_map_then_it_is_replaced_wholesale(self):
        gh = FakeGh(body=BODY_WITH_MAP)
        self.run_script(gh, ["T1: New task (branch: shared; depends on: none)"])
        self.assertNotIn("Old task", gh.body)
        self.assertIn("T1: New task", gh.body)

    def test_given_two_tasks_with_a_dependency_then_both_are_written_in_order(self):
        gh = FakeGh()
        self.run_script(gh, [
            "T1: Backend (branch: shared; depends on: none)",
            "T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1)",
        ])
        self.assertIn(
            "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: -)\n"
            "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)\n",
            gh.body,
        )

    def test_given_a_forward_reference_then_it_refuses_before_any_gh_call(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, ["T1: A (branch: shared; depends on: T2)"])
        self.assertEqual(gh.calls, [])

    def test_given_no_tasks_then_it_refuses_before_any_gh_call(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, [])
        self.assertEqual(gh.calls, [])

    def test_given_the_same_content_then_no_write_happens(self):
        gh = FakeGh(body=BODY_WITH_MAP)
        self.run_script(gh, ["T1: Old task (branch: shared; depends on: none)"])
        self.assertEqual(edits_of(gh), [])

    def test_given_the_read_back_differs_then_it_exits_non_zero(self):
        gh = FakeGh(corrupt_on_read=True)
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh, ["T1: Em dash — task (branch: shared; depends on: none)"])
        self.assertNotEqual(ctx.exception.code, 0)

    def test_main_takes_repeated_task_flags(self):
        gh = FakeGh()
        set_task_map.run_gh = gh
        set_task_map.main([
            "5",
            "--task", "T1: A (branch: shared; depends on: none)",
            "--task", "T2: B (branch: shared; depends on: T1)",
        ])
        self.assertIn("T1: A", gh.body)
        self.assertIn("T2: B", gh.body)


if __name__ == "__main__":
    unittest.main()
