"""Stdlib tests for link-epic-feature.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "link_epic_feature", pathlib.Path(__file__).with_name("link-epic-feature.py")
)
link_epic_feature = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(link_epic_feature)

FEATURE_BODY = "<!-- sdd:begin -->\n**Branch:** sdd/11-magic-link\n**Epic:** _none_\n<!-- sdd:end -->\n"


class FakeGh:
    def __init__(self, epic_labels=("sdd:epic",), epic_state="OPEN",
                 feature_labels=("sdd:feature",), feature_body=FEATURE_BODY,
                 feature_parent=None, corrupt_on_read=False):
        self.epic_labels = list(epic_labels)
        self.epic_state = epic_state
        self.feature_labels = list(feature_labels)
        self.feature_body = feature_body
        self.feature_parent = feature_parent  # int or None
        self.corrupt_on_read = corrupt_on_read
        self.calls = []
        self.body_reads = 0

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        if args[:2] == ["issue", "view"] and args[2] == "1":
            fields = args[args.index("--json") + 1]
            out = {}
            if "state" in fields:
                out["state"] = self.epic_state
            if "labels" in fields:
                out["labels"] = [{"name": n} for n in self.epic_labels]
            if "id" in fields:
                out["id"] = "EPIC_ID"
            return json.dumps(out)
        if args[:2] == ["issue", "view"] and args[2] == "11":
            fields = args[args.index("--json") + 1]
            out = {}
            if "labels" in fields:
                out["labels"] = [{"name": n} for n in self.feature_labels]
            if "body" in fields:
                self.body_reads += 1
                body = self.feature_body
                if self.corrupt_on_read and self.body_reads > 1:
                    body = body.replace("—", "â€”")
                out["body"] = body
            if "id" in fields:
                out["id"] = "FEATURE_ID"
            return json.dumps(out)
        if args[:2] == ["issue", "edit"] and args[2] == "11":
            if "--body-file" in args:
                self.feature_body = stdin
            for label in [args[i + 1] for i, a in enumerate(args) if a == "--add-label"]:
                if label not in self.feature_labels:
                    self.feature_labels.append(label)
            return ""
        if args[:2] == ["api", "graphql"]:
            query = args[args.index("-f") + 1]
            if query.startswith("query=query($id:ID!){ node(id:$id){ ... on Issue { parent"):
                parent = {"number": self.feature_parent} if self.feature_parent else None
                return json.dumps({"data": {"node": {"parent": parent}}})
            if query.startswith("query=mutation"):
                self.feature_parent = 1
                return json.dumps({"data": {"addSubIssue": {"issue": {"number": 1}}}})
            raise AssertionError(f"unexpected graphql query: {query}")
        raise AssertionError(f"unexpected gh call: {args}")


class LinkEpicFeature(unittest.TestCase):
    def test_links_an_unlinked_feature(self):
        gh = FakeGh()
        link_epic_feature.run_gh = gh
        link_epic_feature.link_epic_feature(1, 11)
        self.assertIn("**Epic:** #1\n", gh.feature_body)
        self.assertIn("sdd:epic-feature", gh.feature_labels)
        self.assertEqual(gh.feature_parent, 1)

    def test_refuses_when_the_epic_issue_is_not_an_epic(self):
        gh = FakeGh(epic_labels=[])
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit) as ctx:
            link_epic_feature.link_epic_feature(1, 11)
        self.assertIn("sdd:epic", str(ctx.exception.code))

    def test_refuses_when_the_epic_is_closed(self):
        gh = FakeGh(epic_state="CLOSED")
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit):
            link_epic_feature.link_epic_feature(1, 11)

    def test_refuses_when_the_feature_issue_is_not_a_feature(self):
        gh = FakeGh(feature_labels=[])
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit) as ctx:
            link_epic_feature.link_epic_feature(1, 11)
        self.assertIn("sdd:feature", str(ctx.exception.code))

    def test_refuses_when_already_linked_to_a_different_epic(self):
        gh = FakeGh(feature_body=FEATURE_BODY.replace("_none_", "#9"))
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit) as ctx:
            link_epic_feature.link_epic_feature(1, 11)
        self.assertIn("#9", str(ctx.exception.code))

    def test_already_linked_to_the_same_epic_is_idempotent(self):
        gh = FakeGh(
            feature_body=FEATURE_BODY.replace("_none_", "#1"),
            feature_labels=["sdd:feature", "sdd:epic-feature"],
            feature_parent=1,
        )
        link_epic_feature.run_gh = gh
        link_epic_feature.link_epic_feature(1, 11)
        self.assertFalse(any(c[0][:2] == ["issue", "edit"] for c in gh.calls))

    def test_a_partially_linked_feature_is_completed_not_duplicated(self):
        # Epic line already set, but the label and nesting never landed (a prior
        # partial failure) — re-running should finish the job, not error out.
        gh = FakeGh(feature_body=FEATURE_BODY.replace("_none_", "#1"))
        link_epic_feature.run_gh = gh
        link_epic_feature.link_epic_feature(1, 11)
        self.assertIn("sdd:epic-feature", gh.feature_labels)
        self.assertEqual(gh.feature_parent, 1)

    def test_given_the_read_back_differs_then_it_exits_non_zero(self):
        gh = FakeGh(
            feature_body=FEATURE_BODY.replace("sdd/11-magic-link", "sdd/11-magic — link"),
            corrupt_on_read=True,
        )
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit):
            link_epic_feature.link_epic_feature(1, 11)

    def test_missing_epic_line_is_refused(self):
        gh = FakeGh(feature_body="<!-- sdd:begin -->\n**Branch:** sdd/11-x\n<!-- sdd:end -->\n")
        link_epic_feature.run_gh = gh
        with self.assertRaises(SystemExit):
            link_epic_feature.link_epic_feature(1, 11)


class Cli(unittest.TestCase):
    def test_main_requires_exactly_two_arguments(self):
        with self.assertRaises(SystemExit):
            link_epic_feature.main(["1"])

    def test_main_links(self):
        gh = FakeGh()
        link_epic_feature.run_gh = gh
        link_epic_feature.main(["1", "11"])
        self.assertIn("**Epic:** #1\n", gh.feature_body)


if __name__ == "__main__":
    unittest.main()
