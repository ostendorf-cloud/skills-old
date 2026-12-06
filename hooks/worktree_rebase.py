#!/usr/bin/env python3
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""PreToolUse hook on Bash. Allows `git rebase origin/main`, `git rebase --signoff
origin/main` and `git reset --hard` for a feature branch inside a linked worktree under
`.claude/worktrees`, so an implementer can resolve a conflict on its own branch (ADR 0011).

The allow needs all of these:
- The command is exactly one of the three forms, with no chain, pipe, redirection,
  substitution, quoting trick or other argument, and no `-C` or `cd`.
- The working directory of the call is inside a linked worktree whose real path holds
  `/.claude/worktrees/`. The main checkout never qualifies.
- The checked out branch has a name and is not the default branch. A detached HEAD does
  not qualify.
- The rebase target is `origin/<default>`, the remote tracking default branch of the
  repository.

The hook denies the same three forms when the checked out branch is the default branch,
in any checkout, because `Bash(git rebase:*)` is a static allow. When origin/HEAD is
unset the default branch is a guess (main or master), so the allow stays silent then.

For everything else the hook says nothing and the existing rules decide, the settings
and the other hooks. A deny rule or another hook's deny still wins over this allow, and
an ask rule still prompts. Pushes are out of scope.
"""

import os
import re
import shlex
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

EVENT = "PreToolUse"

WORKTREE_DIR = "/.claude/worktrees/"
# Anything the shell reads as more than plain words.
SHELL_SYNTAX = re.compile(r"[;&|<>$`(){}\\\n\r*?\[\]~!#\"'=]")


def allowed_form(command: str, default: str) -> Optional[str]:
    """The kind of the command, "rebase" or "reset", when it is exactly one of the three
    allowed forms, None otherwise."""
    if SHELL_SYNTAX.search(command):
        return None
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    if words in (
        ["git", "rebase", f"origin/{default}"],
        ["git", "rebase", "--signoff", f"origin/{default}"],
    ):
        return "rebase"
    if words == ["git", "reset", "--hard"]:
        return "reset"
    return None


def linked_worktree(cwd: str) -> Optional[str]:
    """The real top level of cwd when it is a linked worktree under .claude/worktrees,
    None otherwise."""
    top = _common.run_git(["rev-parse", "--show-toplevel"], cwd)
    if not top:
        return None
    real = os.path.realpath(top)
    if WORKTREE_DIR not in real + "/":
        return None
    listing = _common.run_git(["worktree", "list", "--porcelain"], real)
    if listing is None:
        return None
    entries = [
        os.path.realpath(line[len("worktree ") :])
        for line in listing.splitlines()
        if line.startswith("worktree ")
    ]
    # The first entry is the main worktree, only a linked one counts.
    return real if real in entries[1:] else None


def main() -> int:
    payload = _common.read_payload()
    command = ((payload.get("tool_input") or {}).get("command") or "").strip()
    cwd = payload.get("cwd") or None
    if not command.startswith("git ") or not cwd or not os.path.isdir(cwd):
        return _common.emit_empty()
    try:
        default = _common.default_branch(cwd)
        kind = allowed_form(command, default)
        if kind is None:
            return _common.emit_empty()
        # The branch of the call's own checkout, whether main or linked. A detached HEAD
        # reads "HEAD" and is no branch.
        branch = _common.run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
        if not branch:
            return _common.emit_empty()
        if branch == default:
            return _common.deny(
                EVENT,
                f"A {kind} on the default branch {default} is not allowed. "
                "Switch to a feature branch in a worktree first.",
            )
        # Only an allow needs a verified default branch. When origin/HEAD is unset,
        # default_branch guesses main or master, good enough for the deny above and not
        # for an allow, so the hook stays silent then.
        if not _common.run_git(["symbolic-ref", "refs/remotes/origin/HEAD"], cwd):
            return _common.emit_empty()
        worktree = linked_worktree(cwd)
        if worktree is None or branch == "HEAD":
            return _common.emit_empty()
    except Exception:
        return _common.emit_empty()
    return _common.allow(
        EVENT,
        f"A {kind} of {branch} in a linked worktree, never the default branch.",
    )


if __name__ == "__main__":
    sys.exit(_common.run_main(main))
