# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""Tests for merge_scope.py. A fake gh first on the path stands in for the tracker."""

import os
import subprocess
import tempfile
import unittest

from helper import bash_payload, decision, reason, run_hook

ORG = "ostendorf-cloud"


class MergeScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        self.set_labels("[]")
        self.checkout = os.path.join(self.tmp.name, "checkout")
        os.mkdir(self.checkout)

    def set_labels(self, labels_json, exit_code=0):
        """Installs a fake gh whose `pr view --json labels` prints labels_json."""
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w", encoding="utf-8") as handle:
            handle.write(f"#!/bin/sh\necho '{{\"labels\": {labels_json}}}'\nexit {exit_code}\n")
        os.chmod(gh, 0o755)

    def set_origin(self, url):
        subprocess.run(["git", "init", "-q", self.checkout], check=True)
        subprocess.run(["git", "-C", self.checkout, "remote", "add", "origin", url], check=True)

    def run_merge(self, command, extra_env=None):
        env = dict(os.environ)
        for key in ("AGENT_SKILLS_MERGE_ORGANISATIONS", "AGENT_SKILLS_MERGE_ASK_REPOSITORIES"):
            env.pop(key, None)
        env["PATH"] = self.bin + os.pathsep + env.get("PATH", "")
        env.update(extra_env or {})
        return run_hook("merge_scope.py", bash_payload(command, self.checkout), env=env)

    def test_stays_silent_for_a_merge_inside_the_organisation(self):
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/tools --merge")
        self.assertIsNone(decision(out))

    def test_asks_for_a_merge_outside_the_organisation(self):
        out = self.run_merge("gh pr merge 12 --repo someone-else/tools --merge")
        self.assertEqual(decision(out), "ask")
        self.assertIn("someone-else/tools", reason(out))

    def test_asks_for_a_merge_in_an_infrastructure_repository(self):
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/infrastructure --merge")
        self.assertEqual(decision(out), "ask")
        self.assertIn("infrastructure", reason(out))

    def test_asks_for_a_repository_listed_in_the_overlay(self):
        out = self.run_merge(
            f"gh pr merge 12 --repo {ORG}/platform --merge",
            {"AGENT_SKILLS_MERGE_ASK_REPOSITORIES": f"{ORG}/platform"},
        )
        self.assertEqual(decision(out), "ask")

    def test_asks_for_a_release_pull_request(self):
        self.set_labels('[{"name": "release: pending"}]')
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/tools --merge")
        self.assertEqual(decision(out), "ask")
        self.assertIn("release", reason(out))

    def test_asks_for_a_release_please_pull_request(self):
        self.set_labels('[{"name": "autorelease: pending"}]')
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/tools --merge")
        self.assertEqual(decision(out), "ask")

    def test_asks_when_the_labels_cannot_be_read(self):
        self.set_labels("[]", exit_code=1)
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/tools --merge")
        self.assertEqual(decision(out), "ask")

    def test_asks_when_the_repository_cannot_be_resolved(self):
        out = self.run_merge("gh pr merge 12 --merge")
        self.assertEqual(decision(out), "ask")
        self.assertIn("cannot be resolved", reason(out))

    def test_reads_the_repository_from_the_origin_remote(self):
        self.set_origin(f"git@github.com:{ORG}/tools.git")
        out = self.run_merge("gh pr merge 12 --merge")
        self.assertIsNone(decision(out))

    def test_asks_for_an_origin_outside_the_organisation(self):
        self.set_origin("https://github.com/someone-else/tools.git")
        out = self.run_merge("gh pr merge 12 --merge")
        self.assertEqual(decision(out), "ask")

    def test_reads_the_repository_from_a_pull_request_url(self):
        out = self.run_merge(f"gh pr merge https://github.com/{ORG}/tools/pull/12 --merge")
        self.assertIsNone(decision(out))
        out = self.run_merge("gh pr merge https://github.com/someone-else/tools/pull/12")
        self.assertEqual(decision(out), "ask")

    def test_overlay_replaces_the_organisation_list(self):
        env = {"AGENT_SKILLS_MERGE_ORGANISATIONS": "other-org"}
        out = self.run_merge(f"gh pr merge 12 --repo {ORG}/tools --merge", env)
        self.assertEqual(decision(out), "ask")
        out = self.run_merge("gh pr merge 12 --repo other-org/tools --merge", env)
        self.assertIsNone(decision(out))

    def test_ignores_commands_that_are_not_a_merge(self):
        for command in ("gh pr view 12 --repo someone-else/tools", "gh pr review 12 --approve"):
            self.assertIsNone(decision(self.run_merge(command)))

    def test_finds_a_merge_in_a_chain(self):
        out = self.run_merge("gh pr checks 12 && gh pr merge 12 --repo someone-else/tools")
        self.assertEqual(decision(out), "ask")


if __name__ == "__main__":
    unittest.main()
