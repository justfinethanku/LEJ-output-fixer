"""Unit and repository tests for the comment ratchet."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "comment_ratchet", REPO_ROOT / "scripts/comment_ratchet.py"
)
ratchet = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ratchet)


class CommentRatchetTests(unittest.TestCase):
    def test_accepts_directives_and_hash_in_strings(self):
        source = (
            b"#!/usr/bin/env python3\n"
            b"# coding: utf-8\n"
            b'url = "https://example.com/#anchor"  # noqa: E501\n'
            b"value = 1  # type: ignore[assignment]\n"
            b"# SPDX-License-Identifier: MIT\n"
        )
        self.assertEqual(ratchet.count_python_comments(source), (0, 0))

    def test_accepts_shell_shebang_and_shellcheck(self):
        source = (
            b"#!/usr/bin/env bash\n"
            b"# shellcheck disable=SC2086\n"
            b"echo ok\n"
        )
        self.assertEqual(ratchet.count_shell_comments(source), (0, 0))
        self.assertEqual(ratchet.count_shell_comments(source + b"# ordinary\n"), (1, 1))

    def test_rejects_new_file_comments_and_budget_growth(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            budget = root / ".comment-ratchet.json"
            budget.write_text('{"kept.py": 1}\n', encoding="utf-8")
            kept = root / "kept.py"
            kept.write_text("# one-line invariant\npass\n", encoding="utf-8")
            self.assertEqual(ratchet.check(root), [])

            kept.write_text("# line one\n# line two\npass\n", encoding="utf-8")
            self.assertEqual(len(ratchet.check(root)), 1)

            kept.write_text("pass\n", encoding="utf-8")
            new_file = root / "added.py"
            new_file.write_text("# unbudgeted\npass\n", encoding="utf-8")
            self.assertEqual(len(ratchet.check(root, tighten=True)), 1)

            new_file.write_text("pass\n", encoding="utf-8")
            self.assertEqual(ratchet.check(root, tighten=True), [])
            self.assertEqual(budget.read_text(encoding="utf-8"), "{}\n")

    def test_repository_passes_comment_ratchet(self):
        self.assertEqual(ratchet.check(REPO_ROOT), [])


if __name__ == "__main__":
    unittest.main()
