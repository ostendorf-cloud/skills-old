#!/usr/bin/env python3
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""PreToolUse hook on Bash. Denies `gh search issues` and `gh search prs` with `--owner`.

A session works in the repository it started in. An organisation wide search reads the
items of every repository of the owner, which pulls other repositories into the plan.
The form to use is `--repo <owner>/<name>`.

The command is split into parts with _common.command_parts, so any part of a chain that
matches denies. The wrappers in front of `gh` are removed and the subcommand is found
through _common.gh_dispatch, so a flag in front of `search` or `issues` does not hide
the call. Both `--owner org` and `--owner=org` count. Tokens after a lone `--` are
search text and are not read as flags.

Not read: `gh` inside `bash -c '...'` or behind `xargs`. A search qualifier inside the
query text and a `--` given as the value of another flag also pass. A search the user types
with the `!` prefix does not pass through this hook.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

EVENT = "PreToolUse"

SEARCH_KINDS = frozenset({"issues", "prs"})

DENY_REASON = (
    "A session works only in the repository it started in, so an organisation wide "
    "search with --owner is denied. Search that repository with --repo <owner>/<name> "
    "instead."
)


def uses_owner_flag(tokens: list[str]) -> bool:
    for token in tokens:
        if token == "--":
            return False
        if token == "--owner" or token.startswith("--owner="):
            return True
    return False


def is_owner_search(part: str) -> bool:
    tokens = _common.shell_tokens(_common.normalize_command_part(part))
    dispatch = _common.gh_dispatch(tokens)
    if not dispatch or dispatch[0] != "search":
        return False
    kind = _common.subcommand_after(dispatch[1:], space_form_takes_value=True)
    return kind in SEARCH_KINDS and uses_owner_flag(tokens)


def main() -> int:
    payload = _common.read_payload()
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command:
        return _common.emit_empty()

    if any(is_owner_search(part) for part in _common.command_parts(command)):
        return _common.deny(EVENT, DENY_REASON)
    return _common.emit_empty()


if __name__ == "__main__":
    sys.exit(_common.run_main(main))
