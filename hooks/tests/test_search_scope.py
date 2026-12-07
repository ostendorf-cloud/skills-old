# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""Tests for search_scope.py."""

import unittest

from helper import bash_payload, decision, reason, run_hook


def run(command: str) -> dict:
    return run_hook("search_scope.py", bash_payload(command))


class SearchScopeTest(unittest.TestCase):
    def assert_denied(self, command: str) -> None:
        output = run(command)
        self.assertEqual(decision(output), "deny", command)
        self.assertIn("--repo <owner>/<name>", reason(output))

    def assert_allowed(self, command: str) -> None:
        self.assertEqual(run(command), {}, command)

    def test_denies_issue_search_with_owner(self):
        self.assert_denied(
            "gh search issues --owner ostendorf-cloud --state open --json number,title"
        )

    def test_denies_pr_search_with_owner(self):
        self.assert_denied("gh search prs --owner ostendorf-cloud --state open --limit 300")

    def test_denies_owner_with_equals_sign(self):
        self.assert_denied("gh search issues --owner=ostendorf-cloud --state open")

    def test_denies_owner_before_the_search_kind_flags(self):
        self.assert_denied("gh search prs --state open --archived=false --owner ostendorf-cloud")

    def test_denies_owner_search_inside_a_chain(self):
        self.assert_denied("echo start && gh search issues --owner ostendorf-cloud")

    def test_denies_owner_search_behind_an_environment_assignment(self):
        self.assert_denied("GH_HOST=github.com gh search prs --owner ostendorf-cloud")

    def test_denies_owner_search_by_absolute_gh_path(self):
        self.assert_denied("/opt/homebrew/bin/gh search issues --owner ostendorf-cloud")

    def test_allows_search_with_repo(self):
        self.assert_allowed("gh search issues --repo ostendorf-cloud/skills --state open")
        self.assert_allowed("gh search prs --repo ostendorf-cloud/skills --state open")

    def test_allows_issue_and_pr_list_in_the_repository(self):
        self.assert_allowed("gh issue list --state open --json number,title")
        self.assert_allowed("gh pr list --state open --json number,title")

    def test_allows_other_search_kinds_with_owner(self):
        self.assert_allowed("gh search repos --owner ostendorf-cloud")
        self.assert_allowed("gh search code --owner ostendorf-cloud hook")

    def test_ignores_owner_as_search_text_after_double_dash(self):
        self.assert_allowed("gh search issues --repo ostendorf-cloud/skills -- --owner")

    def test_ignores_gh_search_as_text_in_a_quoted_argument(self):
        self.assert_allowed("echo 'gh search issues --owner ostendorf-cloud'")

    def test_ignores_commands_without_gh(self):
        self.assert_allowed("git log --author owner | cat")

    def test_stays_quiet_for_an_empty_or_malformed_payload(self):
        for payload in ({}, {"tool_input": {"command": 5}}, {"tool_input": {}}):
            self.assertEqual(run_hook("search_scope.py", payload), {}, payload)


if __name__ == "__main__":
    unittest.main()
