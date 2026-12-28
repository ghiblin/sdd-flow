"""Stdlib tests for spec_health.py; `git` is faked, real temp dirs for globbing.

Run: python3 -m unittest discover -s scripts -v
"""
import contextlib
import importlib.util
import io
import pathlib
import tempfile
import unittest

_spec = importlib.util.spec_from_file_location(
    "spec_health", pathlib.Path(__file__).with_name("spec_health.py")
)
spec_health = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spec_health)

NOW = 1_700_000_000.0  # fixed "now" so day-math in tests is deterministic
DAY = spec_health.SECONDS_PER_DAY


def fake_git(data: dict[str, dict]):
    """`data` maps a repo-relative path string to {"commits": n, "epoch": e|None}."""

    def run(args):
        path = args[-1]
        info = data[path]
        if "-1" in args:
            return "" if info["epoch"] is None else str(int(info["epoch"]))
        return "\n".join(f"hash{i}" for i in range(info["commits"]))

    return run


class SpecHealth(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo_root = pathlib.Path(self._tmp.name)
        self._write("docs/specs/router.md", "# Router\n")
        self._write("router/RULES.md", "rules\n")

    def _write(self, rel: str, content: str) -> None:
        path = self.repo_root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_given_fresh_spec_and_fresh_module_then_ok(self):
        spec_health.run_git = fake_git(
            {
                "docs/specs/router.md": {"commits": 5, "epoch": NOW - 2 * DAY},
                "router": {"commits": 10, "epoch": NOW - 1 * DAY},
            }
        )
        dirs = spec_health.module_dirs(self.repo_root, "*/RULES.md")
        line = spec_health.check_spec_file(
            self.repo_root, self.repo_root / "docs/specs/router.md", dirs, 30, NOW
        )
        self.assertIn("flag=OK", line)
        self.assertIn("commits=5", line)
        self.assertIn("module=router", line)

    def test_given_module_touched_long_after_spec_then_stale(self):
        spec_health.run_git = fake_git(
            {
                "docs/specs/router.md": {"commits": 3, "epoch": NOW - 90 * DAY},
                "router": {"commits": 20, "epoch": NOW - 1 * DAY},
            }
        )
        dirs = spec_health.module_dirs(self.repo_root, "*/RULES.md")
        line = spec_health.check_spec_file(
            self.repo_root, self.repo_root / "docs/specs/router.md", dirs, 30, NOW
        )
        self.assertIn("flag=STALE", line)

    def test_given_one_commit_then_single_commit_flag(self):
        spec_health.run_git = fake_git(
            {
                "docs/specs/router.md": {"commits": 1, "epoch": NOW - 1 * DAY},
                "router": {"commits": 1, "epoch": NOW - 1 * DAY},
            }
        )
        dirs = spec_health.module_dirs(self.repo_root, "*/RULES.md")
        line = spec_health.check_spec_file(
            self.repo_root, self.repo_root / "docs/specs/router.md", dirs, 30, NOW
        )
        self.assertIn("SINGLE-COMMIT", line)

    def test_given_no_history_then_no_history_flag_and_no_crash(self):
        spec_health.run_git = fake_git(
            {"docs/specs/router.md": {"commits": 0, "epoch": None}}
        )
        dirs = spec_health.module_dirs(self.repo_root, "*/RULES.md")
        line = spec_health.check_spec_file(
            self.repo_root, self.repo_root / "docs/specs/router.md", dirs, 30, NOW
        )
        self.assertIn("flag=NO-HISTORY", line)
        self.assertIn("commits=0", line)

    def test_given_no_matching_module_then_no_module_match(self):
        self._write("docs/specs/unmatched-thing.md", "# Unmatched\n")
        spec_health.run_git = fake_git(
            {"docs/specs/unmatched-thing.md": {"commits": 4, "epoch": NOW - 1 * DAY}}
        )
        dirs = spec_health.module_dirs(self.repo_root, "*/RULES.md")
        line = spec_health.check_spec_file(
            self.repo_root,
            self.repo_root / "docs/specs/unmatched-thing.md",
            dirs,
            30,
            NOW,
        )
        self.assertIn("NO-MODULE-MATCH", line)
        self.assertIn("module=-", line)

    def test_match_module_prefers_exact_name_over_substring(self):
        dirs = [self.repo_root / "router", self.repo_root / "router-legacy"]
        match = spec_health.match_module("router", dirs)
        self.assertEqual(match, self.repo_root / "router")

    def test_match_module_requires_a_whole_token_not_a_raw_substring(self):
        # "ai" must not match "email-validator" just because the letters "ai"
        # happen to sit inside "email" -- a raw `in` substring test would wrongly
        # match this; token-boundary comparison must not.
        dirs = [self.repo_root / "ai"]
        self.assertIsNone(spec_health.match_module("email-validator", dirs))

    def test_match_module_matches_on_a_shared_whole_token(self):
        dirs = [self.repo_root / "http-router"]
        match = spec_health.match_module("router", dirs)
        self.assertEqual(match, self.repo_root / "http-router")

    def test_main_isolates_a_git_failure_to_its_own_file(self):
        self._write("docs/specs/other.md", "# Other\n")

        def run(args):
            path = args[-1]
            if path == "docs/specs/router.md":
                raise SystemExit("git log failed (128)")
            return str(int(NOW - 1 * DAY)) if "-1" in args else "hash0"

        spec_health.run_git = run
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            spec_health.main([str(self.repo_root)])
        lines = out.getvalue().splitlines()
        self.assertTrue(
            any(line.startswith("docs/specs/router.md\tGIT-ERROR") for line in lines)
        )
        self.assertTrue(
            any(
                line.startswith("docs/specs/other.md\t") and "GIT-ERROR" not in line
                for line in lines
            )
        )


if __name__ == "__main__":
    unittest.main()
