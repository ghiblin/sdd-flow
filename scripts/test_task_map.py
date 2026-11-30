"""Stdlib tests for task_map.py (pure parsing/rendering, no I/O).

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "task_map", pathlib.Path(__file__).with_name("task_map.py")
)
task_map = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(task_map)

HEAD = (
    "<!-- sdd:begin -->\n"
    "**Intent:** Add a router\n"
    "**Stage:** planning\n"
    "## Plan\n"
    "Some approach.\n"
)
DECISIONS = "## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
NO_MAP = HEAD + DECISIONS
WITH_MAP = (
    HEAD
    + "## Task Map\n"
    + "- [ ] T1: Backend API (branch: shared; depends on: none; sub-issue: -)\n"
    + "- [ ] T2: Frontend form (branch: dedicated:sdd/42-frontend; depends on: T1; sub-issue: -)\n"
    + DECISIONS
)


class ParseLine(unittest.TestCase):
    def test_given_a_well_formed_line_then_every_field_is_read(self):
        task = task_map.parse_line(
            "- [ ] T1: Backend API (branch: shared; depends on: none; sub-issue: -)"
        )
        self.assertEqual(task.id, "T1")
        self.assertEqual(task.title, "Backend API")
        self.assertEqual(task.branch, "shared")
        self.assertEqual(task.depends_on, ())
        self.assertIsNone(task.sub_issue)
        self.assertFalse(task.done)

    def test_given_a_checked_line_with_deps_and_a_linked_sub_issue_then_it_parses(self):
        task = task_map.parse_line(
            "- [x] T2: Frontend form (branch: dedicated:sdd/42-frontend; depends on: T1,T3; sub-issue: #45)"
        )
        self.assertTrue(task.done)
        self.assertEqual(task.depends_on, ("T1", "T3"))
        self.assertEqual(task.sub_issue, "#45")
        self.assertEqual(task.dedicated_branch, "sdd/42-frontend")

    def test_given_an_uppercase_box_then_it_still_counts_as_done(self):
        task = task_map.parse_line(
            "- [X] T1: A (branch: shared; depends on: none; sub-issue: #1)"
        )
        self.assertTrue(task.done)

    def test_given_a_shared_branch_task_then_dedicated_branch_is_none(self):
        task = task_map.parse_line("- [ ] T1: A (branch: shared; depends on: none; sub-issue: -)")
        self.assertIsNone(task.dedicated_branch)

    def test_given_a_malformed_line_then_it_returns_none(self):
        self.assertIsNone(task_map.parse_line("- [ ] not a task map line"))

    def test_render_round_trips_through_parse(self):
        original = "- [x] T1: A (branch: dedicated:sdd/9-a; depends on: T0; sub-issue: #2)"
        task = task_map.parse_line(original)
        self.assertEqual(task_map.render_task(task), original)


class ParseCreateArg(unittest.TestCase):
    def test_given_the_compact_cli_form_then_it_parses_with_no_sub_issue_and_unchecked(self):
        task = task_map.parse_create_arg("T1: Backend API (branch: shared; depends on: none)")
        self.assertEqual(task.id, "T1")
        self.assertIsNone(task.sub_issue)
        self.assertFalse(task.done)

    def test_given_a_malformed_arg_then_it_exits_non_zero(self):
        with self.assertRaises(SystemExit):
            task_map.parse_create_arg("not the right shape")


class ValidateTasks(unittest.TestCase):
    def tasks(self, *specs):
        return [task_map.parse_create_arg(s) for s in specs]

    def test_given_a_valid_dag_then_it_does_not_raise(self):
        task_map.validate_tasks(self.tasks(
            "T1: A (branch: shared; depends on: none)",
            "T2: B (branch: dedicated:sdd/1-b; depends on: T1)",
        ))

    def test_given_no_tasks_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.validate_tasks([])

    def test_given_a_duplicate_id_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.validate_tasks(self.tasks(
                "T1: A (branch: shared; depends on: none)",
                "T1: B (branch: shared; depends on: none)",
            ))

    def test_given_a_self_dependency_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.validate_tasks(self.tasks("T1: A (branch: shared; depends on: T1)"))

    def test_given_a_forward_reference_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.validate_tasks(self.tasks(
                "T1: A (branch: shared; depends on: T2)",
                "T2: B (branch: shared; depends on: none)",
            ))

    def test_given_a_bad_branch_field_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.validate_tasks(self.tasks("T1: A (branch: somewhere; depends on: none)"))


class SplitForWrite(unittest.TestCase):
    def test_given_no_existing_task_map_then_it_inserts_right_before_open_decisions(self):
        head, tail = task_map.split_for_write("5", NO_MAP)
        self.assertTrue(head.endswith("## Task Map\n"))
        self.assertTrue(tail.startswith("## Open decisions\n"))
        self.assertEqual(head + "content\n" + tail, HEAD + "## Task Map\ncontent\n" + DECISIONS)

    def test_given_an_existing_task_map_then_it_replaces_only_that_block(self):
        head, tail = task_map.split_for_write("5", WITH_MAP)
        self.assertTrue(head.endswith("## Task Map\n"))
        self.assertTrue(tail.startswith("## Open decisions\n"))
        self.assertNotIn("T1:", tail)

    def test_given_an_empty_body_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.split_for_write("5", "")

    def test_given_two_task_map_headings_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.split_for_write("5", WITH_MAP + "## Task Map\n")

    def test_given_no_open_decisions_heading_and_no_task_map_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.split_for_write("5", HEAD)


class SplitExistingBlock(unittest.TestCase):
    def test_given_a_task_map_then_its_lines_are_returned(self):
        head, block, tail = task_map.split_existing_block("5", WITH_MAP)
        self.assertTrue(head.endswith("## Task Map\n"))
        self.assertEqual(sum(1 for line in block if line.startswith("- [")), 2)
        self.assertEqual(head + "\n".join(block + tail), WITH_MAP)

    def test_given_no_task_map_then_it_refuses(self):
        with self.assertRaises(SystemExit):
            task_map.split_existing_block("5", NO_MAP)


class ParseTasks(unittest.TestCase):
    def test_given_no_task_map_then_it_returns_an_empty_list(self):
        self.assertEqual(task_map.parse_tasks("5", NO_MAP), [])

    def test_given_a_task_map_then_every_task_is_parsed_in_order(self):
        tasks = task_map.parse_tasks("5", WITH_MAP)
        self.assertEqual([t.id for t in tasks], ["T1", "T2"])
        self.assertEqual(tasks[1].depends_on, ("T1",))

    def test_given_a_malformed_task_line_then_it_refuses(self):
        bad = WITH_MAP.replace("- [ ] T1: Backend API (branch: shared; depends on: none; sub-issue: -)", "- [ ] garbage")
        with self.assertRaises(SystemExit):
            task_map.parse_tasks("5", bad)


class FindTask(unittest.TestCase):
    def test_given_the_id_exists_then_its_index_and_task_are_returned(self):
        _, block, _ = task_map.split_existing_block("5", WITH_MAP)
        index, task = task_map.find_task("5", block, "T2")
        self.assertEqual(block[index], task_map.render_task(task))
        self.assertEqual(task.id, "T2")

    def test_given_the_id_is_absent_then_it_refuses(self):
        _, block, _ = task_map.split_existing_block("5", WITH_MAP)
        with self.assertRaises(SystemExit):
            task_map.find_task("5", block, "T9")

    def test_given_the_id_appears_twice_then_it_refuses(self):
        _, block, _ = task_map.split_existing_block("5", WITH_MAP)
        block = block + [block[0]]
        with self.assertRaises(SystemExit):
            task_map.find_task("5", block, "T1")


if __name__ == "__main__":
    unittest.main()
