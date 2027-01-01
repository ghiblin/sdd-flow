"""Stdlib tests for set-epic-stage.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s skills/sdd-flow-epic/scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "set_epic_stage", pathlib.Path(__file__).with_name("set-epic-stage.py")
)
set_epic_stage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(set_epic_stage)

BODY = "<!-- sdd:begin -->\n**Stage:** planning\n<!-- sdd:end -->\n"


class FakeGh:
    def __init__(self, body=BODY, labels=("sdd:epic", "sdd:epic-stage:planning"),
                 open_features=(), issue_id="EPIC_ID"):
        self.body = body
        self.labels = list(labels)
        self.open_features = list(open_features)
        self.issue_id = issue_id
        self.calls = []

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        if args[:2] == ["issue", "view"]:
            return json.dumps(
                {"id": self.issue_id, "body": self.body, "labels": [{"name": n} for n in self.labels]}
            )
        if args[:3] == ["api", "graphql", "-f"]:
            nodes = [{"number": n, "state": "OPEN"} for n in self.open_features]
            return json.dumps({"data": {"node": {"subIssues": {"nodes": nodes}}}})
        if args[:2] == ["issue", "edit"]:
            if "--body-file" in args:
                self.body = stdin
            for label in [args[i + 1] for i, a in enumerate(args) if a == "--add-label"]:
                if label not in self.labels:
                    self.labels.append(label)
            for group in [args[i + 1] for i, a in enumerate(args) if a == "--remove-label"]:
                for label in group.split(","):
                    if label in self.labels:
                        self.labels.remove(label)
            return ""
        raise AssertionError(f"unexpected gh call: {args}")


class SetEpicStage(unittest.TestCase):
    def test_given_no_open_features_then_it_moves_to_ready_to_merge(self):
        gh = FakeGh()
        set_epic_stage.run_gh = gh
        set_epic_stage.set_epic_stage(1, "ready-to-merge")
        self.assertIn("**Stage:** ready-to-merge", gh.body)
        self.assertEqual(set(gh.labels), {"sdd:epic", "sdd:epic-stage:ready-to-merge"})

    def test_given_an_open_feature_then_it_refuses(self):
        gh = FakeGh(open_features=[11])
        set_epic_stage.run_gh = gh
        with self.assertRaises(SystemExit) as ctx:
            set_epic_stage.set_epic_stage(1, "ready-to-merge")
        self.assertIn("#11", str(ctx.exception.code))
        self.assertNotIn("**Stage:** ready-to-merge", gh.body)

    def test_ready_to_merge_from_a_stage_other_than_planning_is_refused(self):
        gh = FakeGh(labels=["sdd:epic", "sdd:epic-stage:somethingelse"])
        set_epic_stage.run_gh = gh
        with self.assertRaises(SystemExit):
            set_epic_stage.set_epic_stage(1, "ready-to-merge")

    def test_an_unknown_stage_is_refused(self):
        gh = FakeGh()
        set_epic_stage.run_gh = gh
        with self.assertRaises(SystemExit):
            set_epic_stage.set_epic_stage(1, "bogus")

    def test_a_re_run_already_at_the_target_stage_is_a_no_op_success(self):
        gh = FakeGh(labels=["sdd:epic", "sdd:epic-stage:ready-to-merge"],
                     body="<!-- sdd:begin -->\n**Stage:** ready-to-merge\n<!-- sdd:end -->\n")
        set_epic_stage.run_gh = gh
        set_epic_stage.set_epic_stage(1, "ready-to-merge")
        edits = [c for c in gh.calls if c[0][:2] == ["issue", "edit"]]
        self.assertEqual(edits, [])


class Cli(unittest.TestCase):
    def test_main_moves_the_stage(self):
        gh = FakeGh()
        set_epic_stage.run_gh = gh
        set_epic_stage.main(["1", "ready-to-merge"])
        self.assertIn("**Stage:** ready-to-merge", gh.body)


if __name__ == "__main__":
    unittest.main()
