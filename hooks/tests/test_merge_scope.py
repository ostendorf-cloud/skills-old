# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""Tests for merge_scope.py. A fake gh first on the path stands in for the tracker."""

import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

from helper import HOOKS_DIR, bash_payload, decision, reason, run_hook

sys.path.insert(0, HOOKS_DIR)
from merge_scope import DEFAULT_ORGANISATIONS  # noqa: E402

ORG = DEFAULT_ORGANISATIONS[0]
OTHER = "someone-else"
OVERLAY_VARIABLES = (
    "AGENT_SKILLS_MERGE_ORGANISATIONS",
    "AGENT_SKILLS_MERGE_ASK_REPOSITORIES",
    "AGENT_SKILLS_MERGE_RELEASE_LABELS",
    "GH_REPO",
    "GH_HOST",
)


class MergeScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        self.set_gh(f"{ORG}/tools", "[]")

    def set_gh(self, default_repo, labels_json, repo_exit=0, pr_exit=0):
        """Installs a fake gh. `repo view` prints default_repo, `pr view` prints the labels."""
        script = (
            "#!/bin/sh\n"
            'if [ "$1 $2" = "repo view" ]; then\n'
            f'  echo \'{{"nameWithOwner": "{default_repo}"}}\'\n'
            f"  exit {repo_exit}\n"
            "fi\n"
            f"echo '{{\"labels\": {labels_json}}}'\n"
            f"exit {pr_exit}\n"
        )
        gh = os.path.join(self.bin, "gh")
        with open(gh, "w", encoding="utf-8") as handle:
            handle.write(script)
        os.chmod(gh, 0o755)

    def run_merge(self, command, extra_env=None):
        env = {k: v for k, v in os.environ.items() if k not in OVERLAY_VARIABLES}
        env["PATH"] = self.bin + os.pathsep + env.get("PATH", "")
        env.update(extra_env or {})
        return run_hook("merge_scope.py", bash_payload(command, self.tmp.name), env=env)

    def assert_allows(self, command, extra_env=None):
        self.assertEqual(decision(self.run_merge(command, extra_env)), "allow", command)

    def assert_asks(self, command, extra_env=None):
        self.assertEqual(decision(self.run_merge(command, extra_env)), "ask", command)

    def test_allows_a_merge_inside_the_organisation(self):
        self.assert_allows(f"gh pr merge 12 --repo {ORG}/tools --merge")

    def test_allows_every_allowlisted_argument(self):
        sha = "0123456789abcdef0123456789abcdef01234567"
        self.assert_allows(
            f"gh pr merge feat/x --rebase --delete-branch --match-head-commit {sha} -R {ORG}/tools"
        )
        self.assert_allows(f"gh pr merge 12 --squash --repo={ORG}/tools")

    def test_allows_a_pull_request_url_inside_the_organisation(self):
        self.assert_allows(f"gh pr merge https://github.com/{ORG}/tools/pull/12 --merge")

    def test_allows_a_url_with_the_same_repo_flag(self):
        self.assert_allows(f"gh pr merge https://github.com/{ORG}/tools/pull/12 --repo {ORG}/tools")

    def test_resolves_the_repository_through_gh_when_no_flag_is_given(self):
        self.assert_allows("gh pr merge 12 --merge")

    def test_stays_silent_for_a_command_that_is_no_merge(self):
        for command in ("gh pr view 12", "git log --merges", "ls"):
            self.assertIsNone(decision(self.run_merge(command)), command)

    def test_stays_silent_for_a_quoted_search_pattern_with_g_and_h(self):
        for command in (
            'grep -n "hLogin\\|hPassword\\|hStart" account/handlers_test.go',
            "grep -n 'hLogin\\|hPassword' account/handlers_test.go",
            'rg -n "gh|hg" --glob "*.go"',
        ):
            self.assertIsNone(decision(self.run_merge(command)), command)

    def test_asks_for_a_quoted_word_that_expands_to_gh(self):
        self.assert_asks('"g${x}h" pr merge 12')
        self.assert_asks("g'h' pr merge 12")

    def test_asks_for_a_quoted_script_after_a_shell_wrapper(self):
        self.assert_asks("sh -c '${tool}gh'")
        self.assert_asks("eval '${tool}gh'")

    def test_stays_silent_for_a_git_grep_pattern_with_g_and_h(self):
        self.assertIsNone(decision(self.run_merge("git grep 'pattern with g and h'")))
        self.assertIsNone(decision(self.run_merge("git grep -n 'hLogin|hPassword' -- '*.go'")))

    def test_stays_silent_for_an_rg_pattern_with_g_and_h(self):
        self.assertIsNone(decision(self.run_merge("rg -n 'gh|hg' src")))

    def test_stays_silent_for_a_search_pipeline_without_a_wrapper(self):
        self.assertIsNone(decision(self.run_merge("grep -rn 'hLogin|gh' src | sort | uniq")))

    def test_stays_silent_for_rg_without_a_replace_flag_and_for_grep_recursive(self):
        self.assertIsNone(decision(self.run_merge("rg -in 'gh|hg' src")))
        self.assertIsNone(decision(self.run_merge("grep -rn 'gh|hg' src")))

    def test_asks_for_an_rg_replace_flag_with_a_quoted_pattern(self):
        self.assert_asks("rg -r '${x}gh' pr src")
        self.assert_asks("rg -nr '${x}gh' pr src")
        self.assert_asks("rg --replace '${x}gh' pr src")
        self.assert_asks("rg --replace='${x}gh' pr src")

    def test_asks_for_an_rg_replace_flag_written_with_quotes_or_shortened(self):
        for flag in ("'-r'", '"-r"', "\\-r", "'--replace'", "--repl", "--replac", '"--repl"'):
            self.assert_asks(f"rg {flag} '${{x}}gh' pr src")

    def test_asks_for_a_function_that_shadows_a_search_tool(self):
        self.assert_asks("grep() { ${x}; }; grep '${x}gh' pr")
        self.assert_asks("function rg { ${x}; }; rg '${x}gh' pr")

    def test_asks_for_a_search_tool_given_by_path(self):
        self.assert_asks("./grep '${x}gh' pr")
        self.assert_asks("/tmp/rg '${x}gh' pr")

    def test_asks_for_a_search_tool_piped_into_a_shell_wrapper(self):
        self.assert_asks("rg --replace '${x}gh' pr src | sh")
        self.assert_asks("grep '${x}gh' src | bash")

    def test_asks_for_a_quoted_script_after_an_interpreter_outside_the_wrappers(self):
        self.assert_asks("awk 'BEGIN{system(g\"h\")}'")
        self.assert_asks("awk -f '${script}gh'")

    def test_asks_for_a_merge_outside_the_organisation(self):
        out = self.run_merge(f"gh pr merge 12 --repo {OTHER}/tools --merge")
        self.assertEqual(decision(out), "ask")
        self.assertIn(f"{OTHER}/tools", reason(out))

    def test_asks_when_the_default_repository_is_outside_the_organisation(self):
        self.set_gh(f"{OTHER}/tools", "[]")
        self.assert_asks("gh pr merge 12 --merge")

    def test_asks_when_the_default_repository_cannot_be_resolved(self):
        self.set_gh(f"{ORG}/tools", "[]", repo_exit=1)
        self.assert_asks("gh pr merge 12 --merge")

    def test_asks_for_a_merge_in_an_infrastructure_repository(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/infrastructure --merge")

    def test_asks_for_a_repository_listed_in_the_overlay(self):
        env = {"AGENT_SKILLS_MERGE_ASK_REPOSITORIES": f"{ORG}/platform"}
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/platform --merge", env)

    def test_overlay_replaces_the_organisation_list(self):
        env = {"AGENT_SKILLS_MERGE_ORGANISATIONS": "other-org"}
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --merge", env)
        self.assert_allows("gh pr merge 12 --repo other-org/tools --merge", env)

    def test_asks_for_a_release_pull_request(self):
        self.set_gh(f"{ORG}/tools", '[{"name": "release: pending"}]')
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --merge")

    def test_asks_for_a_release_please_pull_request(self):
        self.set_gh(f"{ORG}/tools", '[{"name": "autorelease: pending"}]')
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --merge")

    def test_asks_for_a_renamed_release_label_from_the_overlay(self):
        self.set_gh(f"{ORG}/tools", '[{"name": "Ship It"}]')
        command = f"gh pr merge 12 --repo {ORG}/tools --merge"
        self.assert_allows(command)
        self.assert_asks(command, {"AGENT_SKILLS_MERGE_RELEASE_LABELS": "ship it"})

    def test_asks_when_the_labels_cannot_be_read(self):
        self.set_gh(f"{ORG}/tools", "[]", pr_exit=1)
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --merge")

    def test_asks_for_the_repo_flag_before_merge(self):
        self.assert_asks(f"gh pr merge --repo {OTHER}/tools 12")

    def test_asks_for_the_repo_flag_before_the_pr_noun(self):
        self.assert_asks(f"gh --repo {OTHER}/tools pr merge 12")

    def test_asks_for_the_repo_flag_between_gh_and_merge(self):
        self.assert_asks(f"gh pr -R {OTHER}/tools merge 12")

    def test_asks_for_the_attached_short_repo_flag(self):
        self.assert_asks(f"gh pr merge 12 -R{OTHER}/tools")

    def test_asks_for_the_short_repo_flag_with_an_equals_sign(self):
        self.assert_asks(f"gh pr merge 12 -R={OTHER}/tools")

    def test_asks_for_gh_repo_as_a_prefix(self):
        self.assert_asks(f"GH_REPO={OTHER}/tools gh pr merge 12 --merge")

    def test_asks_for_gh_repo_through_env(self):
        self.assert_asks(f"env GH_REPO={OTHER}/tools gh pr merge 12 --merge")

    def test_asks_for_gh_repo_exported_earlier(self):
        self.assert_asks(f"export GH_REPO={OTHER}/tools && gh pr merge 12 --merge")

    def test_asks_for_gh_repo_in_the_hook_environment(self):
        self.assert_asks("gh pr merge 12 --merge", {"GH_REPO": f"{OTHER}/tools"})

    def test_asks_for_a_gh_host_prefix(self):
        self.assert_asks("GH_HOST=example.com gh pr merge 12 --merge")

    def test_asks_when_the_url_and_the_repo_flag_name_different_repositories(self):
        url = f"https://github.com/{OTHER}/tools/pull/12"
        self.assert_asks(f"gh pr merge {url} --repo {ORG}/tools")

    def test_asks_for_a_url_outside_the_organisation(self):
        self.assert_asks(f"gh pr merge https://github.com/{OTHER}/tools/pull/12")

    def test_asks_for_a_url_on_another_host(self):
        self.assert_asks(f"gh pr merge https://example.com/{ORG}/tools/pull/12")

    def test_asks_for_the_admin_flag(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --admin")

    def test_asks_for_the_auto_flag(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --auto")

    def test_asks_for_a_body_flag(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --body 'text'")

    def test_asks_for_a_second_selector(self):
        self.assert_asks(f"gh pr merge 12 13 --repo {ORG}/tools")

    def test_asks_for_a_malformed_match_head_commit(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools --match-head-commit nothex")

    def test_asks_for_a_merge_in_a_chain(self):
        self.assert_asks(f"gh pr checks 12 && gh pr merge 12 --repo {ORG}/tools")

    def test_asks_for_a_merge_followed_by_a_second_command(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools; echo done")

    def test_asks_for_a_command_that_shlex_cannot_split(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools 'unterminated")

    def test_asks_for_a_command_substitution_in_the_selector(self):
        self.assert_asks(f"gh pr merge $(echo 12) --repo {ORG}/tools")

    def test_asks_for_a_redirection(self):
        self.assert_asks(f"gh pr merge 12 --repo {ORG}/tools > out.txt")

    def test_asks_for_a_wrapped_gh(self):
        self.assert_asks(f"sudo gh pr merge 12 --repo {ORG}/tools")

    def test_asks_for_a_quoted_gh(self):
        self.assert_asks(f'"gh" pr merge 12 --repo {ORG}/tools')

    def test_asks_for_a_gh_split_by_quotes(self):
        self.assert_asks(f"g'h' pr merge 12 --repo {ORG}/tools")

    def test_asks_for_a_quoted_merge_subcommand(self):
        self.assert_asks(f"gh pr 'merge' 12 --repo {ORG}/tools")

    def test_asks_for_a_merge_split_by_quotes(self):
        self.assert_asks(f'gh pr m"erge" 12 --repo {ORG}/tools')

    def test_asks_for_a_merge_with_a_backslash(self):
        self.assert_asks(f"gh pr mer\\ge 12 --repo {ORG}/tools")

    def test_asks_for_a_merge_inside_bash_c(self):
        self.assert_asks(f"bash -c 'gh pr merge 12 --repo {ORG}/tools'")

    def test_asks_for_a_merge_piped_into_a_shell(self):
        self.assert_asks(f"echo 'gh pr merge 12 --repo {ORG}/tools' | sh")

    def test_asks_for_a_merge_inside_eval(self):
        self.assert_asks(f'eval "gh pr merge 12 --repo {ORG}/tools"')

    def test_asks_for_a_merge_through_xargs(self):
        self.assert_asks(f"echo 12 | xargs gh pr merge --repo {ORG}/tools")

    def test_asks_for_a_merge_spelled_with_a_shell_expansion_or_continuation(self):
        spellings = (
            "gh pr merg\\\ne 12",
            "g\\\nh pr merge 12",
            "gh pr me$''rge 12",
            "gh pr me${x}rge 12",
            "gh pr me$@rge 12",
            "gh pr me``rge 12",
            "gh pr me$(true)rge 12",
            "g${x}h pr merge 12",
        )
        for spelling in spellings:
            with self.subTest(spelling=spelling):
                self.assert_asks(spelling)

    def test_asks_for_a_merge_in_a_command_substitution(self):
        self.assert_asks("echo $(gh pr merge 12)")

    def test_asks_for_a_merge_behind_leading_words_or_inside_a_substitution(self):
        commands = (
            "A=1 B=2 C=3 gh pr merge 5 --admin",
            "nice -n 5 gh pr merge 5 --admin",
            "sudo -u x gh pr merge 5 --admin",
            "env -i PATH=x gh pr merge 5 --admin",
            "echo a b $(gh pr merge 5 --admin)",
            'echo a b "$(gh pr merge 5 --admin)"',
            "echo a b `gh pr merge 5 --admin`",
            'echo a b "`gh pr merge 5 --admin`"',
            "cat a b <(gh pr merge 5 --admin)",
            "timeout -s KILL 30 gh pr merge 5 --admin",
            "find . -exec gh pr merge 5 --admin \\;",
            "script -q /dev/null gh pr merge 5 --admin",
            "time gh pr merge 5 --admin",
            "(gh pr merge 5 --admin)",
            "if true; then gh pr merge 5 --admin; fi",
            "python3 -c \"import os; os.system('gh pr merge 5 --admin')\"",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assert_asks(command)

    def test_stays_silent_for_a_path_or_an_assignment_named_gh(self):
        for command in (
            "X=gh pr merge",
            "echo a b /opt/gh pr merge",
            "echo 'a' \"$(echo gh)\" merge",
        ):
            with self.subTest(command=command):
                self.assertIsNone(decision(self.run_merge(command)), command)

    def test_stays_silent_for_a_parenthesis_in_a_quoted_commit_message(self):
        commands = (
            'rg "fix(hooks): gh pr merge" docs',
            'git log "fix(hooks): gh and merge"',
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertIsNone(decision(self.run_merge(command)), command)

    def test_stays_silent_when_text_only_names_gh_and_merge(self):
        commands = (
            "gh issue comment 5 --body-file x",
            "gh pr view 5 --json mergeable",
            "git commit -m 'docs: explain gh pr merge'",
            "gh pr create --title 'feat: merge without asking' --body-file body.md",
            "rg -n 'gh pr merge' docs",
            "gh run list --branch merge-queue",
            "git log --grep merge -- hooks/gh.py",
        )
        for command in commands:
            with self.subTest(command=command):
                self.assertIsNone(decision(self.run_merge(command)), command)

    def test_returns_an_empty_response_for_a_non_git_command_and_runs_no_subprocess(self):
        import contextlib
        import io
        import json

        import merge_scope

        for command in ["ls -la /tmp && echo hello | wc -l", "make test", "mise x -- go build"]:
            buffer = io.StringIO()
            payload = bash_payload(command, self.tmp.name)
            with contextlib.ExitStack() as stack:
                stack.enter_context(contextlib.redirect_stdout(buffer))
                stack.enter_context(
                    unittest.mock.patch.object(subprocess, "run", side_effect=AssertionError)
                )
                stack.enter_context(
                    unittest.mock.patch.object(subprocess, "Popen", side_effect=AssertionError)
                )
                stack.enter_context(
                    unittest.mock.patch.object(
                        merge_scope._common, "read_payload", return_value=payload
                    )
                )
                merge_scope.main()
            self.assertEqual(json.loads(buffer.getvalue()), {}, command)

    def test_still_asks_for_the_forms_a_merge_hides_in(self):
        for command in [
            "gh pr merge 12 --admin",
            "sudo -u ci gh pr merge 12",
            "mise x gh@2 -- gh pr merge 12 --repo someone-else/tools",
            "FOO=1 env gh pr merge 12",
            "echo ok; gh pr merge 12 --auto",
            "sh -c 'gh pr merge 12'",
            'bash -c "gh pr merge 12"',
            "g'h' pr merge 12",
            "gh pr me$@rge 12",
            "g${x}h pr merge 12",
            "${GH} pr list",
            "$(echo gh) pr merge 12",
            "eval gh pr merge 12",
            "echo 'gh pr merge 12' | sh",
            "xargs gh pr merge < numbers.txt",
        ]:
            with self.subTest(command=command):
                self.assert_asks(command)

    def test_asks_when_the_check_raises_after_the_command_is_read(self):
        import contextlib
        import io
        import json

        import merge_scope

        def fail(command, cwd):
            raise RuntimeError("boom")

        buffer = io.StringIO()
        payload = bash_payload(f"gh pr merge 12 --repo {ORG}/tools", self.tmp.name)
        with contextlib.ExitStack() as stack:
            stack.enter_context(contextlib.redirect_stdout(buffer))
            stack.enter_context(unittest.mock.patch.object(merge_scope, "ask_reason", fail))
            stack.enter_context(
                unittest.mock.patch.object(merge_scope._common, "read_payload", lambda: payload)
            )
            merge_scope.main()
        output = json.loads(buffer.getvalue())
        self.assertEqual(decision(output), "ask")


if __name__ == "__main__":
    unittest.main()
