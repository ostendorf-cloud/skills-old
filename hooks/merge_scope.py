#!/usr/bin/env python3
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""PreToolUse hook on Bash. Asks the user before `gh pr merge` unless the merge is covered
by the no confirmation rule: the pull request belongs to a listed organisation, is not a
release pull request and does not sit in an infrastructure repository.

The hook sees the scope only. Review verdict and CI state are rules the session follows.

The repository comes from `--repo` or `-R`, else from a pull request URL argument, else from
the `origin` remote of the session directory. A repository the hook cannot resolve asks.
A release pull request carries a `release: ...` or `autorelease: ...` label. The hook reads
the labels with one `gh pr view` call, and a failed call asks.

The organisation list is the constant DEFAULT_ORGANISATIONS, replaced by the comma
separated AGENT_SKILLS_MERGE_ORGANISATIONS. The infrastructure repository is a repository
name that is, or starts or ends with, `infra` or `infrastructure` (dash separated), plus the
owner/name entries of AGENT_SKILLS_MERGE_ASK_REPOSITORIES. The local overlay sets both
variables through its `env` block.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

EVENT = "PreToolUse"

# The one place the organisation name lives. Replaced through the overlay.
DEFAULT_ORGANISATIONS = ("ostendorf-cloud",)

ORGANISATIONS_ENV = "AGENT_SKILLS_MERGE_ORGANISATIONS"
ASK_REPOSITORIES_ENV = "AGENT_SKILLS_MERGE_ASK_REPOSITORIES"

INFRASTRUCTURE_NAME = re.compile(r"(^|-)(infra|infrastructure)(-|$)")
RELEASE_LABEL = re.compile(r"^(auto)?release:")
PULL_URL = re.compile(r"^https?://[^/\s]+/([^/\s]+)/([^/\s]+)/pull/\d+")
REMOTE_URL = re.compile(r"[:/]([^/:\s]+)/([^/\s]+?)(?:\.git)?/?$")

MERGE_VALUE_FLAGS = {
    "-b",
    "--body",
    "-F",
    "--body-file",
    "-t",
    "--subject",
    "-A",
    "--author-email",
    "--match-head-commit",
}
REPO_FLAGS = ("--repo", "-R")


def split_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def organisations() -> list[str]:
    configured = split_list(os.environ.get(ORGANISATIONS_ENV, ""))
    return [item.lower() for item in (configured or list(DEFAULT_ORGANISATIONS))]


def ask_repositories() -> list[str]:
    return [item.lower() for item in split_list(os.environ.get(ASK_REPOSITORIES_ENV, ""))]


def merge_arguments(tokens: list[str]) -> Optional[tuple[Optional[str], Optional[str]]]:
    """The (selector, repo flag value) of a `gh pr merge` token list, or None for any
    other command. Each element is None when the command does not give it."""
    dispatch = _common.gh_dispatch(tokens)
    if len(dispatch) < 2 or dispatch[0] != "pr":
        return None
    if _common.subcommand_after(dispatch[1:], space_form_takes_value=True) != "merge":
        return None

    rest = tokens[tokens.index("merge") + 1 :] if "merge" in tokens else []
    selector: Optional[str] = None
    repo: Optional[str] = None
    index = 0
    while index < len(rest):
        token = rest[index]
        if token in REPO_FLAGS:
            repo = rest[index + 1] if index + 1 < len(rest) else None
            index += 2
        elif token.startswith("--repo="):
            repo = token[len("--repo=") :]
            index += 1
        elif token in MERGE_VALUE_FLAGS:
            index += 2
        elif token.startswith("-"):
            index += 1
        else:
            if selector is None:
                selector = token
            index += 1
    return selector, repo


def owner_and_name(spec: str) -> Optional[tuple[str, str]]:
    """The lowercase (owner, name) of `[HOST/]OWNER/REPO`, or None."""
    parts = [part for part in spec.strip().split("/") if part]
    if len(parts) < 2:
        return None
    return parts[-2].lower(), parts[-1].lower()


def resolve_repository(
    selector: Optional[str], repo_flag: Optional[str], cwd: Optional[str]
) -> Optional[tuple[str, str]]:
    if repo_flag:
        return owner_and_name(repo_flag)
    if selector:
        match = PULL_URL.match(selector)
        if match:
            return match.group(1).lower(), match.group(2).lower()
    remote = _common.run_git(["remote", "get-url", "origin"], cwd)
    if not remote:
        return None
    match = REMOTE_URL.search(remote)
    if not match:
        return None
    return match.group(1).lower(), match.group(2).lower()


def is_release_pull_request(
    selector: Optional[str], repo_flag: Optional[str], cwd: Optional[str]
) -> bool:
    """Whether the pull request carries a release label. True when the labels cannot be read,
    so an unknown pull request asks."""
    command = ["gh", "pr", "view"]
    if selector:
        command.append(selector)
    if repo_flag:
        command += ["--repo", repo_flag]
    command += ["--json", "labels"]
    try:
        result = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=10, env=os.environ.copy()
        )
        if result.returncode != 0:
            return True
        labels = json.loads(result.stdout).get("labels") or []
        names = [str(label.get("name", "")) for label in labels]
    except Exception:
        return True
    return any(RELEASE_LABEL.match(name.lower()) for name in names)


def ask_reason(part: str, cwd: Optional[str]) -> Optional[str]:
    """Why the merge in part needs the user's yes, or None when it is covered."""
    try:
        tokens = shlex.split(part)
    except ValueError:
        return None
    parsed = merge_arguments(tokens)
    if parsed is None:
        return None
    selector, repo_flag = parsed

    resolved = resolve_repository(selector, repo_flag, cwd)
    if resolved is None:
        return "The repository of this merge cannot be resolved."
    owner, name = resolved
    if owner not in organisations():
        return f"{owner}/{name} is outside the organisations that merge without confirmation."
    if INFRASTRUCTURE_NAME.search(name) or f"{owner}/{name}" in ask_repositories():
        return f"{owner}/{name} is an infrastructure repository."
    if is_release_pull_request(selector, repo_flag, cwd):
        return "This is a release pull request, or its labels could not be read."
    return None


def main() -> int:
    payload = _common.read_payload()
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not command:
        return _common.emit_empty()
    cwd = payload.get("cwd") or None

    for raw_part in _common.command_parts(command):
        part = _common.normalize_command_part(raw_part)
        if _common.command_name(part) != "gh":
            continue
        reason = ask_reason(part, cwd)
        if reason:
            return _common.ask(EVENT, f"{reason} A merge here needs an explicit yes from the user.")

    return _common.emit_empty()


if __name__ == "__main__":
    sys.exit(_common.run_main(main))
