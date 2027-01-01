"""Stdlib tests for create-epic-issue.py; `gh` is faked, GitHub is never reached.

Run: python3 -m unittest discover -s skills/sdd-flow-epic/scripts -v
"""
import importlib.util
import json
import pathlib
import unittest

_spec = importlib.util.spec_from_file_location(
    "create_epic_issue", pathlib.Path(__file__).with_name("create-epic-issue.py")
)
create_epic_issue = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(create_epic_issue)


class FakeGh:
    """Records every `gh` call and plays GitHub's side of the issue."""

    def __init__(self, number=42, corrupt_on_read=False):
        self.number = number
        self.corrupt_on_read = corrupt_on_read
        self.calls = []
        self.body = None
        self.labels = []

    def __call__(self, args, stdin=None):
        self.calls.append((list(args), stdin))
        if args[:2] == ["issue", "create"]:
            self.body = stdin
            self.labels = [args[i + 1] for i, a in enumerate(args) if a == "--label"]
            return f"https://github.com/o/r/issues/{self.number}"
        if args[:2] == ["issue", "edit"]:
            if "--body-file" in args:
                self.body = stdin
            return ""
        if args[:2] == ["issue", "view"]:
            body = self.body.replace("—", "â€”") if self.corrupt_on_read else self.body
            return json.dumps(
                {"body": body, "labels": [{"name": n} for n in self.labels]}
            )
        raise AssertionError(f"unexpected gh call: {args}")


class CreateEpicIssue(unittest.TestCase):
    def run_script(self, gh, **kwargs):
        create_epic_issue.run_gh = gh
        kwargs.setdefault("use_cases", ["Sign up with a magic link", "Sign in with a magic link"])
        kwargs.setdefault("decisions", [])
        return create_epic_issue.create_epic_issue(slug="passwordless-auth", **kwargs)

    def test_given_two_use_cases_when_created_then_issue_has_epic_labels(self):
        gh = FakeGh()
        self.run_script(gh)
        create_args = gh.calls[0][0]
        self.assertEqual(create_args[:4], ["issue", "create", "--title", "passwordless-auth"])
        self.assertEqual(gh.labels, ["sdd:epic", "sdd:epic-stage:planning"])

    def test_given_a_created_issue_then_body_branch_carries_the_real_number(self):
        gh = FakeGh(number=77)
        number = self.run_script(gh)
        self.assertEqual(number, 77)
        self.assertIn("**Branch:** sdd/epic-77-passwordless-auth\n", gh.body)

    def test_fewer_than_two_use_cases_is_refused_before_any_gh_call(self):
        gh = FakeGh()
        create_epic_issue.run_gh = gh
        with self.assertRaises(SystemExit):
            create_epic_issue.create_epic_issue("passwordless-auth", ["only one"], [])
        self.assertEqual(gh.calls, [])

    def test_the_base_definition_of_done_is_always_present(self):
        gh = FakeGh(number=5)
        self.run_script(gh)
        self.assertIn(
            "## Definition of done\n"
            "- Every linked feature issue is closed and merged into the epic branch, "
            "and the epic branch is merged into main.\n",
            gh.body,
        )

    def test_extra_done_criteria_render_after_the_base_one(self):
        gh = FakeGh(number=5)
        self.run_script(gh, done=["Magic links expire after 15 minutes"])
        self.assertIn(
            "and the epic branch is merged into main.\n"
            "- Magic links expire after 15 minutes\n",
            gh.body,
        )

    def test_components_and_data_model_render_under_their_own_headings(self):
        gh = FakeGh(number=5)
        self.run_script(
            gh,
            components=["auth-service (new)", "user-api (existing)"],
            data_model=["Session (new)", "User (update: add last_login_at)"],
        )
        self.assertIn(
            "## Components\n- auth-service (new)\n- user-api (existing)\n"
            "## Data model\n- Session (new)\n- User (update: add last_login_at)\n",
            gh.body,
        )

    def test_body_matches_the_template_with_no_leading_whitespace(self):
        gh = FakeGh(number=5)
        self.run_script(gh, decisions=["Which identity provider?"])
        self.assertEqual(
            gh.body,
            "<!-- sdd:begin -->\n"
            "**Intent:** Sign up with a magic link; Sign in with a magic link\n"
            "**Stage:** planning\n"
            "**Branch:** sdd/epic-5-passwordless-auth\n"
            "## Use cases\n"
            "- Sign up with a magic link\n"
            "- Sign in with a magic link\n"
            "## Why\n"
            "_none_\n"
            "## Rules\n"
            "_none_\n"
            "## Components\n"
            "_none_\n"
            "## Data model\n"
            "_none_\n"
            "## Definition of done\n"
            "- Every linked feature issue is closed and merged into the epic branch, "
            "and the epic branch is merged into main.\n"
            "## Open decisions\n"
            "- [ ] Which identity provider?\n"
            "<!-- sdd:end -->\n",
        )

    def test_given_the_read_back_differs_then_the_error_says_not_to_create_another(self):
        gh = FakeGh(number=93, corrupt_on_read=True)
        with self.assertRaises(SystemExit) as ctx:
            self.run_script(gh, why="Requests — currently — fan out ad hoc")
        self.assertIn("#93", str(ctx.exception.code))
        self.assertIn("instead of creating another", str(ctx.exception.code))

    def test_slug_must_be_kebab_case(self):
        create_epic_issue.run_gh = FakeGh()
        with self.assertRaises(SystemExit):
            create_epic_issue.create_epic_issue("Not A Slug", ["a", "b"], [])

    def test_a_multi_line_use_case_is_refused_before_any_gh_call(self):
        gh = FakeGh()
        create_epic_issue.run_gh = gh
        with self.assertRaises(SystemExit):
            create_epic_issue.create_epic_issue(
                "passwordless-auth", ["one\ntwo", "three"], []
            )
        self.assertEqual(gh.calls, [])

    def test_resolved_decisions_render_before_open_ones_as_checked_lines(self):
        gh = FakeGh(number=5)
        self.run_script(
            gh,
            decisions=["Which identity provider?"],
            resolved_decisions=["Scope boundary settled? -> yes, web only"],
        )
        self.assertIn(
            "## Open decisions\n"
            "- [x] Scope boundary settled? → yes, web only\n"
            "- [ ] Which identity provider?\n"
            "<!-- sdd:end -->\n",
            gh.body,
        )

    def test_a_resolved_decision_without_the_separator_is_refused_before_any_gh_call(self):
        gh = FakeGh()
        with self.assertRaises(SystemExit):
            self.run_script(gh, resolved_decisions=["no separator here"])
        self.assertEqual(gh.calls, [])


class Cli(unittest.TestCase):
    def test_main_prints_the_issue_number(self):
        gh = FakeGh(number=9)
        create_epic_issue.run_gh = gh
        import contextlib
        import io

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            create_epic_issue.main(
                [
                    "--slug", "passwordless-auth",
                    "--use-case", "Sign up with a magic link",
                    "--use-case", "Sign in with a magic link",
                    "--decision", "Q1?",
                ]
            )
        self.assertEqual(out.getvalue().strip(), "9")
        self.assertIn("- [ ] Q1?\n", gh.body)


if __name__ == "__main__":
    unittest.main()
