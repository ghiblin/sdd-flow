"""Stdlib tests for validate-tasks.py; `gh` is faked, git runs on a throwaway repo.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest

_spec = importlib.util.spec_from_file_location(
    "validate_tasks", pathlib.Path(__file__).with_name("validate-tasks.py")
)
validate_tasks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(validate_tasks)

BODY_NO_MAP = (
    "<!-- sdd:begin -->\n"
    "**Branch:** sdd/5-slug\n"
    "## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
)


def body_with_tasks(*lines: str) -> str:
    return (
        "<!-- sdd:begin -->\n"
        "**Branch:** sdd/5-slug\n"
        "## Task Map\n"
        + "\n".join(lines)
        + "\n## Open decisions\n- [ ] _none_\n<!-- sdd:end -->\n"
    )


class FakeGh:
    """Serves the main issue's body and a map of sub-issue number -> state."""

    def __init__(self, body=BODY_NO_MAP, states=None):
        self.body = body
        self.states = dict(states or {})
        self.calls = []

    def __call__(self, args):
        self.calls.append(list(args))
        if args[:2] == ["issue", "view"] and args[-1] == "body":
            return json.dumps({"body": self.body})
        if args[:2] == ["issue", "view"] and args[-1] == "state":
            number = args[2]
            return json.dumps({"state": self.states.get(number, "OPEN")})
        raise AssertionError(f"unexpected gh call: {args}")


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


class Repo(unittest.TestCase):
    """A repo with `sdd/5-slug` as the feature branch and a merged-back dedicated branch."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = pathlib.Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.com")
        git(self.repo, "config", "user.name", "T")
        git(self.repo, "config", "commit.gpgsign", "false")
        self.n = 0
        self._commit("chore: base")
        git(self.repo, "checkout", "-q", "-b", "sdd/5-slug")
        self._commit("feat: shared work (#42)")

    def _commit(self, subject):
        self.n += 1
        (self.repo / f"f{self.n}.txt").write_text(f"{self.n}\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", subject)

    def merge_dedicated_branch(self, name="sdd/5-frontend"):
        git(self.repo, "checkout", "-q", "-b", name)
        self._commit(f"feat: dedicated work ({name})")
        git(self.repo, "checkout", "-q", "sdd/5-slug")
        git(self.repo, "merge", "-q", "--no-ff", "-m", f"merge {name}", name)

    def leave_unmerged_branch(self, name="sdd/5-frontend"):
        git(self.repo, "checkout", "-q", "-b", name)
        self._commit(f"feat: dedicated work ({name})")
        git(self.repo, "checkout", "-q", "sdd/5-slug")

    def validate(self, gh):
        validate_tasks.run_gh = gh
        return validate_tasks.validate(5, repo=self.repo)


class NoTaskMap(Repo):
    def test_given_no_task_map_then_it_passes_trivially(self):
        ok, problems, has_map = self.validate(FakeGh())
        self.assertTrue(ok)
        self.assertEqual(problems, [])
        self.assertFalse(has_map)


class SharedBranchTask(Repo):
    def test_given_a_checked_closed_shared_task_then_it_passes(self):
        body = body_with_tasks(
            "- [x] T1: Backend (branch: shared; depends on: none; sub-issue: #42)"
        )
        ok, problems, has_map = self.validate(FakeGh(body=body, states={"42": "CLOSED"}))
        self.assertTrue(ok, problems)
        self.assertTrue(has_map)

    def test_given_an_unchecked_task_then_it_fails(self):
        body = body_with_tasks(
            "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: #42)"
        )
        ok, problems, _ = self.validate(FakeGh(body=body, states={"42": "CLOSED"}))
        self.assertFalse(ok)
        self.assertIn("not checked off yet", problems[0])

    def test_given_a_checked_task_whose_sub_issue_reopened_then_it_fails(self):
        # Checked off, but the sub-issue itself drifted back open since.
        body = body_with_tasks(
            "- [x] T1: Backend (branch: shared; depends on: none; sub-issue: #42)"
        )
        ok, problems, _ = self.validate(FakeGh(body=body, states={"42": "OPEN"}))
        self.assertFalse(ok)
        self.assertIn("is not closed", problems[0])

    def test_given_a_checked_task_with_no_linked_sub_issue_then_it_fails(self):
        body = body_with_tasks(
            "- [x] T1: Backend (branch: shared; depends on: none; sub-issue: -)"
        )
        ok, problems, _ = self.validate(FakeGh(body=body))
        self.assertFalse(ok)
        self.assertIn("no linked sub-issue", problems[0])


class DedicatedBranchTask(Repo):
    def test_given_a_merged_dedicated_branch_then_it_passes(self):
        self.merge_dedicated_branch()
        body = body_with_tasks(
            "- [x] T1: Frontend (branch: dedicated:sdd/5-frontend; depends on: none; sub-issue: #7)"
        )
        ok, problems, _ = self.validate(FakeGh(body=body, states={"7": "CLOSED"}))
        self.assertTrue(ok, problems)

    def test_given_an_unmerged_dedicated_branch_then_it_fails(self):
        self.leave_unmerged_branch()
        body = body_with_tasks(
            "- [x] T1: Frontend (branch: dedicated:sdd/5-frontend; depends on: none; sub-issue: #7)"
        )
        ok, problems, _ = self.validate(FakeGh(body=body, states={"7": "CLOSED"}))
        self.assertFalse(ok)
        self.assertIn("is not merged into", problems[0])


class MultipleTasks(Repo):
    def test_given_one_good_and_one_bad_task_then_only_the_bad_one_is_reported(self):
        body = body_with_tasks(
            "- [x] T1: Backend (branch: shared; depends on: none; sub-issue: #42)",
            "- [ ] T2: Frontend (branch: dedicated:sdd/5-frontend; depends on: T1; sub-issue: -)",
        )
        ok, problems, _ = self.validate(FakeGh(body=body, states={"42": "CLOSED"}))
        self.assertFalse(ok)
        self.assertEqual(len(problems), 1)
        self.assertIn("T2", problems[0])


class Main(Repo):
    def test_main_exits_zero_with_no_task_map(self):
        import contextlib
        import io

        validate_tasks.run_gh = FakeGh()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = validate_tasks.main(["5", "--repo", str(self.repo)])
        self.assertEqual(code, 0)
        self.assertIn("no task map", out.getvalue())

    def test_main_exits_non_zero_and_prints_each_problem(self):
        import contextlib
        import io

        body = body_with_tasks(
            "- [ ] T1: Backend (branch: shared; depends on: none; sub-issue: -)"
        )
        validate_tasks.run_gh = FakeGh(body=body)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = validate_tasks.main(["5", "--repo", str(self.repo)])
        self.assertEqual(code, 1)
        self.assertIn("T1", err.getvalue())


if __name__ == "__main__":
    unittest.main()
