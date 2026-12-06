#!/usr/bin/env python3
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""SessionStart hook. Adds the ledger of the current workstream as context.

The ledger is one Markdown file per workstream in the session start directory:
<start dir>/.ledger/<stream>.md. See the Ledger section of rules/main-session.md.

The ledger directory comes from AGENT_SKILLS_LEDGER_DIR when set. Otherwise it is the
`.ledger` directory in the session start directory: CLAUDE_PROJECT_DIR when it names a
directory, else the payload cwd, which follows a `cd`. The hook never searches parent directories.
A `.ledger` with files that `git ls-files` lists is repository content, for example from a
cloned third party repository, and is ignored. A git failure counts as untracked.
Files that resolve outside the ledger directory, for example through a symlink, are ignored.
It never guesses a path that does not exist.

The stream comes from AGENT_SKILLS_STREAM when set. Otherwise it is the first line of
the file `<ledger dir>/current`. A stream name holds letters, digits, dot, dash and
underscore only and does not start with a dot, so it can never leave the ledger directory.

The content is emitted for every SessionStart source: startup, resume, clear and compact.
It is cut at MAX_CHARS, the harness cuts additional context at 10000 characters.

Warnings come first, so the cut never hides them. The hook only reads the file, it never
runs gh. It warns when:
- the `## Inventory` section has no line `Inventory read: YYYY-MM-DD`, with an optional
  ` HH:MM` after the date. Date and time are UTC.
- the line holds an invalid date or time, for example 2026-13-45 or 24:00. The warning names it.
- that date is older than 24 hours, or in the future. A date without a time is fresh on the
  same UTC day only.
- the ledger is larger than MAX_CHARS.

With no ledger, no stream or an empty file the hook prints `{}` and exits 0. So does a
payload with a non empty agent_id, which marks a subagent, and any unexpected error.
"""

import datetime
import os
import re
import subprocess
import sys
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _common  # noqa: E402

EVENT_START = "SessionStart"
ENV_DIR = "AGENT_SKILLS_LEDGER_DIR"
ENV_STREAM = "AGENT_SKILLS_STREAM"
ENV_PROJECT = "CLAUDE_PROJECT_DIR"
LEDGER_DIRNAME = ".ledger"
CURRENT_NAME = "current"
STREAM_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")
MAX_CHARS = 8000
HEADER = "Ledger of the current workstream, file {path}. The issue and gh state win over it.\n\n"
CUT_NOTE = "\n\n[ledger cut, read the file for the rest]"
MAX_AGE = datetime.timedelta(hours=24)
INVENTORY_HEADING = re.compile(r"^## Inventory\b.*$", re.MULTILINE)
NEXT_HEADING = re.compile(r"^## ", re.MULTILINE)
# The line is matched loosely, so a bad value gets its own warning. The value is checked next.
INVENTORY_READ = re.compile(
    r"^Inventory read: ([0-9]{4}-[0-9]{2}-[0-9]{2})(?: ([0-9]{2}:[0-9]{2}))?[ \t]*$",
    re.MULTILINE,
)
# A fixed pattern, not time.fromisoformat: Python 3.15 reads 24:00 as 00:00, older ones reject it.
INVENTORY_TIME = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]")
WARN_MISSING = (
    "the ledger has no `Inventory read: YYYY-MM-DD` line in its `## Inventory` section. "
    "Read all open issues and pull requests of the organisation before the next status table."
)
WARN_INVALID = (
    "the `Inventory read:` line holds the invalid value `{stamp}`. "
    "Write a real UTC date as YYYY-MM-DD, optionally followed by a time as HH:MM."
)
WARN_STALE = (
    "the inventory was read on {stamp} UTC, more than 24 hours ago. "
    "Read all open issues and pull requests of the organisation again."
)
WARN_OTHER_DAY = (
    "the inventory date {stamp} is not today in UTC. "
    "A date without a time holds for its UTC day only. "
    "Read all open issues and pull requests of the organisation again."
)
WARN_FUTURE = (
    "the inventory was read on {stamp} UTC, which is in the future. "
    "Read all open issues and pull requests again and write the current UTC date."
)
WARN_SIZE = (
    "the ledger has {size} characters, over the limit of {limit}. The end is cut. "
    "Shorten it: merge no action items into one line per repository, "
    "drop merged and closed items, shorten finished rows."
)


def ledger_dir(cwd: str) -> Optional[str]:
    """The ledger directory: the environment variable, else `.ledger` in cwd when it is a
    directory that git does not track. Parent directories are never searched."""
    configured = os.environ.get(ENV_DIR, "").strip()
    if configured:
        return configured if os.path.isdir(configured) else None
    candidate = os.path.join(cwd, LEDGER_DIRNAME)
    if not os.path.isdir(candidate) or git_tracks(cwd):
        return None
    return candidate


def git_tracks(cwd: str) -> bool:
    """True when git tracks a file below `.ledger` in cwd. Any failure counts as untracked."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "--", LEDGER_DIRNAME],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError, ValueError):
        return False
    return result.returncode == 0 and bool(result.stdout.strip())


def inside(directory: str, path: str) -> bool:
    """True when path resolves to a file inside directory, links followed."""
    base = os.path.realpath(directory)
    return os.path.commonpath([base, os.path.realpath(path)]) == base


def read_inside(directory: str, path: str) -> Optional[str]:
    """The stripped text of a file that resolves inside directory, else None."""
    try:
        if not inside(directory, path):
            return None
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return text.strip() or None


def stream_name(directory: str) -> Optional[str]:
    """The current stream: the environment variable, else the first line of `current`."""
    name = os.environ.get(ENV_STREAM, "").strip()
    if not name:
        text = read_inside(directory, os.path.join(directory, CURRENT_NAME))
        name = text.splitlines()[0].strip() if text else ""
    return name if STREAM_NAME.fullmatch(name) else None


def inventory_section(text: str) -> Optional[str]:
    """The body of the `## Inventory` section, up to the next `## ` heading, else None."""
    match = INVENTORY_HEADING.search(text)
    if not match:
        return None
    rest = text[match.end() :]
    following = NEXT_HEADING.search(rest)
    return rest[: following.start()] if following else rest


def inventory_warning(text: str, now: datetime.datetime) -> Optional[str]:
    """A warning when the inventory date is missing, invalid or too old, else None.

    A date without a time is fresh only on the same UTC day, so it is never older than 24
    hours. A date in the future is never fresh. The warning text holds only the matched
    digits, dashes, colon and space of the line, never other ledger content.
    """
    section = inventory_section(text)
    match = INVENTORY_READ.search(section) if section is not None else None
    if not match:
        return WARN_MISSING
    date_text, time_text = match.group(1), match.group(2)
    stamp = date_text + (" " + time_text if time_text else "")
    try:
        day = datetime.date.fromisoformat(date_text)
    except ValueError:
        return WARN_INVALID.format(stamp=stamp)
    if time_text is None:
        today = now.date()
        if day == today:
            return None
        return (
            WARN_FUTURE.format(stamp=stamp) if day > today else WARN_OTHER_DAY.format(stamp=stamp)
        )
    if not INVENTORY_TIME.fullmatch(time_text):
        return WARN_INVALID.format(stamp=stamp)
    hour, minute = int(time_text[:2]), int(time_text[3:])
    read = datetime.datetime(
        day.year, day.month, day.day, hour, minute, tzinfo=datetime.timezone.utc
    )
    if read > now:
        return WARN_FUTURE.format(stamp=stamp)
    return WARN_STALE.format(stamp=stamp) if now - read > MAX_AGE else None


def warnings(text: str, now: datetime.datetime) -> str:
    """The warning block for a ledger text, empty when there is nothing to warn about."""
    found = []
    inventory = inventory_warning(text, now)
    if inventory:
        found.append(inventory)
    if len(text) > MAX_CHARS:
        found.append(WARN_SIZE.format(size=len(text), limit=MAX_CHARS))
    return "".join(f"WARNING: {line}\n" for line in found) + ("\n" if found else "")


def build(cwd: str, now: Optional[datetime.datetime] = None) -> Optional[str]:
    directory = ledger_dir(cwd)
    if not directory:
        return None
    stream = stream_name(directory)
    if not stream:
        return None
    path = os.path.join(directory, f"{stream}.md")
    text = read_inside(directory, path)
    if not text:
        return None
    notice = warnings(text, now or datetime.datetime.now(datetime.timezone.utc))
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + CUT_NOTE
    return HEADER.format(path=path) + notice + text


def start_dir(payload: dict) -> str:
    """The session start directory: CLAUDE_PROJECT_DIR when it names a directory, else the
    payload cwd, else the process cwd. The payload cwd follows a `cd`, the variable does not."""
    project = os.environ.get(ENV_PROJECT, "").strip()
    if project and os.path.isdir(project):
        return project
    return payload.get("cwd") or os.getcwd()


def main() -> int:
    payload = _common.read_payload()
    if payload.get("hook_event_name") != EVENT_START or payload.get("agent_id"):
        return _common.emit_empty()
    message = build(start_dir(payload))
    if not message:
        return _common.emit_empty()
    return _common.context(EVENT_START, message)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.exit(_common.emit_empty())
