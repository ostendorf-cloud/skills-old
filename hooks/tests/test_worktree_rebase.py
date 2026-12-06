# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""Tests for worktree_rebase.py. Each test builds a throwaway repository with a linked
worktree under a `.claude/worktrees` directory. No command of a test is executed."""

import os
import subprocess
import tempfile
import unittest

from helper import bash_payload, decision, run_hook

IDENTITY = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
REBASE = "git rebase origin/main"
SIGNOFF = "git rebase --signoff origin/main"
RESET = "git reset --hard"


def git(cwd, *args):
    subprocess.run(["git", *IDENTITY, *args], cwd=cwd, check=True, capture_output=True)


class WorktreeRebaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.realpath(os.path.join(self.tmp.name, "repo"))
        os.mkdir(self.repo)
        git(self.repo, "init", "-b", "main")
        git(self.repo, "commit", "--allow-empty", "-m", "chore: init")
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        self.worktree = os.path.join(self.repo, ".claude", "worktrees", "feat", "x")
        git(self.repo, "worktree", "add", "-b", "feat/x", self.worktree)

    def run_in(self, command, cwd):
        return decision(run_hook("worktree_rebase.py", bash_payload(command, cwd)))

    def test_allows_rebase_in_worktree_on_feature_branch(self):
        self.assertEqual(self.run_in(REBASE, self.worktree), "allow")

    def test_allows_signoff_rebase_in_worktree_on_feature_branch(self):
        self.assertEqual(self.run_in(SIGNOFF, self.worktree), "allow")

    def test_allows_reset_hard_in_worktree_on_feature_branch(self):
        self.assertEqual(self.run_in(RESET, self.worktree), "allow")

    def test_allows_from_a_subdirectory_of_the_worktree(self):
        sub = os.path.join(self.worktree, "sub")
        os.mkdir(sub)
        self.assertEqual(self.run_in(REBASE, sub), "allow")

    def test_denies_rebase_on_default_branch_in_main_checkout(self):
        for command in (REBASE, SIGNOFF):
            self.assertEqual(self.run_in(command, self.repo), "deny", command)

    def test_stays_silent_for_reset_hard_on_default_branch(self):
        self.assertIsNone(self.run_in(RESET, self.repo))

    def test_denies_rebase_on_default_branch_when_origin_head_is_unset(self):
        git(self.repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        for command in (REBASE, SIGNOFF):
            self.assertEqual(self.run_in(command, self.repo), "deny", command)

    def test_silent_in_worktree_when_origin_head_is_unset(self):
        git(self.repo, "symbolic-ref", "--delete", "refs/remotes/origin/HEAD")
        for command in (REBASE, SIGNOFF, RESET):
            self.assertIsNone(self.run_in(command, self.worktree), command)

    def test_silent_for_other_commands_on_default_branch(self):
        for command in ("git rebase origin/develop", "git reset --soft", "git status"):
            self.assertIsNone(self.run_in(command, self.repo), command)

    def test_denies_rebase_on_feature_branch_in_main_checkout(self):
        git(self.repo, "switch", "-c", "feat/y")
        for command in (REBASE, SIGNOFF):
            self.assertEqual(self.run_in(command, self.repo), "deny", command)

    def test_stays_silent_for_reset_hard_on_feature_branch_in_main_checkout(self):
        git(self.repo, "switch", "-c", "feat/y")
        self.assertIsNone(self.run_in(RESET, self.repo))

    def test_denies_rebase_on_default_branch_in_worktree(self):
        git(self.repo, "switch", "-c", "feat/z")
        other = os.path.join(self.repo, ".claude", "worktrees", "main-copy")
        git(self.repo, "worktree", "add", "--force", other, "main")
        for command in (REBASE, SIGNOFF):
            self.assertEqual(self.run_in(command, other), "deny", command)
        self.assertIsNone(self.run_in(RESET, other))

    def test_silent_on_detached_head_in_worktree(self):
        git(self.worktree, "switch", "--detach")
        for command in (REBASE, SIGNOFF, RESET):
            self.assertIsNone(self.run_in(command, self.worktree), command)

    def test_silent_on_detached_head_in_main_checkout(self):
        git(self.repo, "switch", "--detach")
        for command in (REBASE, SIGNOFF, RESET):
            self.assertIsNone(self.run_in(command, self.repo), command)

    def test_denies_rebase_in_linked_worktree_outside_claude_worktrees(self):
        outside = os.path.join(self.tmp.name, "elsewhere")
        git(self.repo, "worktree", "add", "-b", "feat/o", outside)
        for command in (REBASE, SIGNOFF):
            self.assertEqual(self.run_in(command, outside), "deny", command)
        self.assertIsNone(self.run_in(RESET, outside))

    def test_silent_for_other_rebase_targets_and_arguments(self):
        for command in (
            "git rebase origin/develop",
            "git rebase main",
            "git rebase -i origin/main",
            "git rebase --onto origin/main HEAD~1",
            "git rebase --signoff origin/main --exec true",
            "git reset --hard origin/main",
            "git reset --hard HEAD~1",
            "git reset --soft",
            "git reset",
        ):
            self.assertIsNone(self.run_in(command, self.worktree), command)

    def test_silent_for_a_command_with_more_than_the_form(self):
        for command in (
            f"{REBASE} && git push --force origin feat/x",
            f"{RESET}; git push origin main",
            f"{RESET} | cat",
            f"cd / && {RESET}",
            f"git -C {self.repo} reset --hard",
            f"GIT_DIR={self.repo}/.git {RESET}",
            f"{RESET} $(echo x)",
            f"{RESET} > out.txt",
            f'bash -c "{RESET}"',
        ):
            self.assertIsNone(self.run_in(command, self.worktree), command)

    def test_silent_for_a_directory_outside_a_repository(self):
        self.assertIsNone(self.run_in(RESET, self.tmp.name))

    def test_silent_without_a_working_directory(self):
        out = run_hook("worktree_rebase.py", bash_payload(RESET))
        self.assertIsNone(decision(out))

    def test_never_denies_reset_hard(self):
        git(self.repo, "switch", "-c", "feat/y")
        for cwd in (self.repo, self.worktree, self.tmp.name):
            self.assertNotEqual(self.run_in(RESET, cwd), "deny", cwd)

    def test_silent_for_other_spellings_of_a_rebase(self):
        for command in (
            "git rebase -q origin/main",
            "git rebase -S origin/main",
            "git rebase origin/main --signoff",
        ):
            self.assertIsNone(self.run_in(command, self.repo), command)

    def test_never_denies_a_push(self):
        self.assertIsNone(self.run_in("git push --force origin main", self.repo))

    def test_prints_empty_object_for_unparseable_input(self):
        out = run_hook("worktree_rebase.py", {"tool_input": None})
        self.assertEqual(out, {})


if __name__ == "__main__":
    unittest.main()
