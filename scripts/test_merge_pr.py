"""Stdlib unit tests for merge_pr's pure helpers. Run: python3 -m unittest scripts.test_merge_pr -v"""
import importlib.util
import pathlib
import subprocess
import tempfile
import unittest

_spec = importlib.util.spec_from_file_location(
    "merge_pr", pathlib.Path(__file__).with_name("merge_pr.py")
)
merge_pr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(merge_pr)


def _git(args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class ParseOwnerRepo(unittest.TestCase):
    def test_ssh_alias_host(self):
        self.assertEqual(
            merge_pr.parse_owner_repo("git@github.me:ghiblin/diet-pal.git"),
            "ghiblin/diet-pal",
        )

    def test_https(self):
        self.assertEqual(
            merge_pr.parse_owner_repo("https://github.com/ghiblin/diet-pal"),
            "ghiblin/diet-pal",
        )

    def test_garbage_raises(self):
        with self.assertRaises(SystemExit):
            merge_pr.parse_owner_repo("not-a-url")


class IssueNumberFromBranch(unittest.TestCase):
    def test_extracts_number(self):
        self.assertEqual(
            merge_pr.issue_number_from_branch("sdd/42-per-event-rescore-fix"), 42
        )

    def test_multi_digit(self):
        self.assertEqual(merge_pr.issue_number_from_branch("sdd/1234-x"), 1234)

    def test_non_sdd_branch_raises(self):
        with self.assertRaises(SystemExit):
            merge_pr.issue_number_from_branch("main")

    def test_no_number_raises(self):
        with self.assertRaises(SystemExit):
            merge_pr.issue_number_from_branch("sdd/foo-bar")


class ParseBranch(unittest.TestCase):
    def test_a_feature_branch_is_not_an_epic(self):
        self.assertEqual(merge_pr.parse_branch("sdd/42-my-feature"), (42, False))

    def test_an_epic_branch_is_recognized(self):
        self.assertEqual(merge_pr.parse_branch("sdd/epic-7-passwordless-auth"), (7, True))

    def test_a_non_sdd_branch_raises(self):
        with self.assertRaises(SystemExit):
            merge_pr.parse_branch("main")


class WorktreeLookup(unittest.TestCase):
    """find_worktree_for_branch / local_branch_exists against a real repo,
    so the --pr path (which has no worktree-name to go by) is exercised the
    same way `git worktree list --porcelain` actually formats its output."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = pathlib.Path(self._tmp.name) / "repo"
        self.repo.mkdir()
        _git(["init", "-q", "-b", "main"], cwd=self.repo)
        _git(["config", "user.email", "test@example.com"], cwd=self.repo)
        _git(["config", "user.name", "Test"], cwd=self.repo)
        (self.repo / "README.md").write_text("x")
        _git(["add", "README.md"], cwd=self.repo)
        _git(["commit", "-q", "-m", "init"], cwd=self.repo)

    def test_finds_worktree_on_matching_branch(self):
        worktree_dir = pathlib.Path(self._tmp.name) / "some-other-dir-name"
        _git(
            ["worktree", "add", "-b", "sdd/7-my-feature", str(worktree_dir), "main"],
            cwd=self.repo,
        )
        found = merge_pr.find_worktree_for_branch(self.repo, "sdd/7-my-feature")
        self.assertEqual(found.resolve(), worktree_dir.resolve())

    def test_returns_none_when_no_worktree_matches(self):
        self.assertIsNone(merge_pr.find_worktree_for_branch(self.repo, "sdd/9-absent"))

    def test_local_branch_exists(self):
        _git(["branch", "sdd/7-my-feature"], cwd=self.repo)
        self.assertTrue(merge_pr.local_branch_exists(self.repo, "sdd/7-my-feature"))
        self.assertFalse(merge_pr.local_branch_exists(self.repo, "sdd/9-absent"))


if __name__ == "__main__":
    unittest.main()
