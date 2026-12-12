"""Stdlib unit tests for the sdd_worktree_guard PreToolUse hook.

Run: python3 -m unittest scripts.test_sdd_worktree_guard -v
"""
import importlib.util
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

HOOK = pathlib.Path(__file__).resolve().parent.parent / "hooks" / "scripts" / "sdd_worktree_guard.py"


def _load():
    spec = importlib.util.spec_from_file_location("sdd_worktree_guard", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_hook(data):
    """Run the hook as Claude Code does: JSON on stdin, decision on stdout."""
    result = subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(data), capture_output=True, text=True
    )
    return result.returncode, result.stdout


class WithMainAndWorktree(unittest.TestCase):
    """A real repo with a linked worktree, the way `superpowers:using-git-worktrees` makes one."""

    def setUp(self):
        self.guard = _load()
        self.tmp = tempfile.TemporaryDirectory()
        self.main = str(pathlib.Path(self.tmp.name, "main"))
        self.worktree = str(pathlib.Path(self.tmp.name, "wt"))
        subprocess.run(["git", "init", "-q", self.main], check=True)
        subprocess.run(["git", "-C", self.main, "config", "user.email", "a@b.c"], check=True)
        subprocess.run(["git", "-C", self.main, "config", "user.name", "a"], check=True)
        subprocess.run(["git", "-C", self.main, "commit", "-q", "--allow-empty", "-m", "init"], check=True)
        subprocess.run(["git", "-C", self.main, "worktree", "add", "-q", "-b", "feat", self.worktree], check=True)
        pathlib.Path(self.main, "src").mkdir()
        pathlib.Path(self.main, "src", "lib.rs").write_text("", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def decide(self, command, cwd=None):
        return self.guard.decide({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.main})

    def tool(self, name, cwd=None, **tool_input):
        return self.guard.decide({"tool_name": name, "tool_input": tool_input, "cwd": cwd or self.main})

    # -- Edit/Write/NotebookEdit --

    def test_given_edit_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.tool("Edit", file_path=f"{self.main}/src/lib.rs", old_string="a", new_string="b"))

    def test_given_write_of_a_new_file_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.tool("Write", file_path=f"{self.main}/scratch.md", content=""))

    def test_given_notebook_edit_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.tool("NotebookEdit", notebook_path=f"{self.main}/x.ipynb"))

    def test_given_edit_in_the_worktree_when_checked_then_allowed(self):
        self.assertIsNone(self.tool("Edit", file_path=f"{self.worktree}/src/lib.rs", old_string="a", new_string="b"))

    def test_given_write_of_a_new_file_in_the_worktree_when_checked_then_allowed(self):
        self.assertIsNone(self.tool("Write", file_path=f"{self.worktree}/scratch.md", content=""))

    def test_given_write_outside_any_repo_when_checked_then_allowed(self):
        with tempfile.TemporaryDirectory() as outside:
            self.assertIsNone(self.tool("Write", file_path=f"{outside}/scratch.md", content=""))

    # -- Bash: write commands --

    def test_given_a_bare_write_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("rm src/lib.rs"))
        self.assertIsNotNone(self.decide("touch new.txt"))
        self.assertIsNotNone(self.decide("mkdir newdir"))

    def test_given_cd_into_the_worktree_before_a_write_when_checked_then_allowed(self):
        self.assertIsNone(self.decide(f"cd {self.worktree} && rm -f whatever.txt"))

    def test_given_git_dash_c_worktree_before_a_write_command_when_checked_then_still_denied(self):
        # `git -C <worktree>` moves only `git`, not the shell: a bare `rm` right after it
        # still runs in the hook's own cwd (the main checkout).
        self.assertIsNotNone(self.decide(f"git -C {self.worktree} status && rm new.txt"))

    def test_given_a_read_only_command_in_the_main_checkout_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("cat src/lib.rs"))
        self.assertIsNone(self.decide("ls -la"))
        self.assertIsNone(self.decide("grep -n lib src/lib.rs"))

    def test_given_a_redirect_into_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("echo hi > scratch.md"))

    def test_given_a_redirect_outside_the_repo_when_checked_then_allowed(self):
        with tempfile.TemporaryDirectory() as outside:
            self.assertIsNone(self.decide(f"echo hi > {outside}/scratch.md"))

    def test_given_a_redirect_to_dev_null_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("make test > /dev/null"))

    def test_given_sed_in_place_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("sed -i s/a/b/ src/lib.rs"))

    def test_given_sed_in_place_in_the_worktree_when_checked_then_allowed(self):
        self.assertIsNone(self.decide(f"cd {self.worktree} && sed -i s/a/b/ src/lib.rs"))

    def test_given_sed_without_in_place_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("sed -n -e /x/p src/lib.rs"))

    def test_given_dd_writing_into_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("dd if=/dev/zero of=src/lib.rs"))

    def test_given_dd_reading_from_the_main_checkout_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("dd if=src/lib.rs of=/dev/null"))

    # -- git/gh themselves are never flagged --

    def test_given_git_worktree_add_run_from_the_main_checkout_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("git worktree add -b other ../other"))

    def test_given_git_commit_in_the_main_checkout_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("git commit -am wip"))

    def test_given_gh_issue_view_when_checked_then_allowed(self):
        self.assertIsNone(self.decide("gh issue view 1"))

    # -- cp/mv: the conservative "any operand" rule --

    def test_given_mv_of_a_main_checkout_file_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide(f"mv src/lib.rs {self.worktree}/lib.rs"))

    def test_given_cp_from_the_main_checkout_into_the_worktree_when_checked_then_denied(self):
        # The source is read from the main checkout — still flagged; see module docstring.
        self.assertIsNotNone(self.decide(f"cp src/lib.rs {self.worktree}/lib.rs"))

    def test_given_cp_entirely_within_the_worktree_when_checked_then_allowed(self):
        self.assertIsNone(self.decide(f"cd {self.worktree} && cp src/lib.rs src/lib2.rs"))

    # -- pushd/popd unknown-directory escalation --

    def test_given_a_bare_popd_with_no_earlier_pushd_before_a_write_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("popd && rm new.txt"))

    def test_given_pushd_into_the_worktree_then_popd_before_a_write_when_checked_then_denied(self):
        # A `popd` back to the main checkout, then a write there.
        self.assertIsNotNone(self.decide(f"pushd {self.worktree} > /dev/null && popd > /dev/null && rm new.txt"))

    # -- subshells / pipes: every candidate directory is checked --

    def test_given_a_cd_in_a_subshell_when_checked_then_the_outer_write_still_sees_the_start_dir(self):
        self.assertIsNotNone(self.decide(f"(cd {self.worktree}) && rm new.txt"))

    def test_given_env_or_sudo_before_a_write_in_the_main_checkout_when_checked_then_denied(self):
        self.assertIsNotNone(self.decide("env X=1 rm src/lib.rs"))
        self.assertIsNotNone(self.decide("sudo tee src/lib.rs"))

    # -- no git repo at all: nothing to protect --

    def test_given_no_git_repo_when_checked_then_everything_is_allowed(self):
        with tempfile.TemporaryDirectory() as plain:
            data = {"tool_name": "Write", "tool_input": {"file_path": f"{plain}/x.txt", "content": ""}, "cwd": plain}
            self.assertIsNone(self.guard.decide(data))

    # -- smoke test: the hook as a real subprocess --

    def test_given_a_denied_write_when_run_as_a_subprocess_then_prints_a_deny_decision(self):
        data = {"tool_name": "Bash", "tool_input": {"command": "rm src/lib.rs"}, "cwd": self.main}
        code, out = run_hook(data)
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_given_an_allowed_command_when_run_as_a_subprocess_then_prints_nothing(self):
        data = {"tool_name": "Bash", "tool_input": {"command": "git status"}, "cwd": self.main}
        code, out = run_hook(data)
        self.assertEqual(code, 0)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
