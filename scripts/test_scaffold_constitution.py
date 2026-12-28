"""Stdlib tests for scaffold-constitution.py; real temp dirs, no subprocess.

Run: python3 -m unittest discover -s scripts -v
"""
import importlib.util
import pathlib
import tempfile
import unittest

_spec = importlib.util.spec_from_file_location(
    "scaffold_constitution", pathlib.Path(__file__).with_name("scaffold-constitution.py")
)
scaffold_constitution = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scaffold_constitution)

TEMPLATE = "# Project constitution\n\nsome template content\n"


class ScaffoldConstitution(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo_root = pathlib.Path(self._tmp.name)
        self.template = self.repo_root.parent / "template.md"
        self.template.write_text(TEMPLATE, encoding="utf-8")
        self.addCleanup(self.template.unlink)

    def test_given_no_constitution_then_it_is_created_from_the_template(self):
        result = scaffold_constitution.scaffold(self.repo_root, self.template, 200)
        self.assertEqual(result, "created constitution.md")
        self.assertEqual(
            (self.repo_root / "constitution.md").read_text(encoding="utf-8"), TEMPLATE
        )

    def test_given_an_existing_short_constitution_then_it_is_left_untouched(self):
        existing = "# Mine\n\nmy own rules\n"
        (self.repo_root / "constitution.md").write_text(existing, encoding="utf-8")
        result = scaffold_constitution.scaffold(self.repo_root, self.template, 200)
        self.assertEqual(result, "present constitution.md")
        self.assertEqual(
            (self.repo_root / "constitution.md").read_text(encoding="utf-8"), existing
        )

    def test_given_an_oversized_constitution_then_it_warns_but_does_not_overwrite(self):
        existing = "\n".join(f"line {i}" for i in range(250))
        (self.repo_root / "constitution.md").write_text(existing, encoding="utf-8")
        result = scaffold_constitution.scaffold(self.repo_root, self.template, 200)
        self.assertIn("WARN", result)
        self.assertIn("250 lines", result)
        self.assertIn("over the 200 recommended", result)
        self.assertEqual(
            (self.repo_root / "constitution.md").read_text(encoding="utf-8"), existing
        )

    def test_given_a_constitution_exactly_at_the_threshold_then_no_warning(self):
        existing = "\n".join(f"line {i}" for i in range(200))
        (self.repo_root / "constitution.md").write_text(existing, encoding="utf-8")
        result = scaffold_constitution.scaffold(self.repo_root, self.template, 200)
        self.assertEqual(result, "present constitution.md")


if __name__ == "__main__":
    unittest.main()
