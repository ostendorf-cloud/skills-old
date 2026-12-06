#!/usr/bin/env python3
# Copyright 2026 Simon Ostendorf
# SPDX-License-Identifier: Apache-2.0
"""PreToolUse hook on Bash. Decides whether a `gh pr merge` needs the user's yes.

The hook allows a merge only when it verifies the safe case, and asks for every other
command that mentions a merge. It stays silent for a command that is no merge at all.
`gh pr merge` has no static allow or ask rule in settings. A failure of the hook, a crash
or a timeout, blocks the call through `onFailure: block` in the manifest. An exception after
the command is read asks. The auto mode classifier is a second line of defence, not the gate.

A command mentions a merge by its shell structure, not its text. After backslash newline
pairs are removed, a part counts when one of its first three words is gh, or is not a plain
literal and may expand to gh, and the next words are no plain literals or name `merge`. So
`g'h' pr merge`, `gh pr me$@rge` and `g${x}h pr merge` count, a commit message or a search
pattern naming gh and merge does not. A shell wrapper (`sh`, `bash`, `zsh`, `eval`, `xargs`,
`ssh`, a pipe into a shell) hides a script, so a command with one is matched on its text with
the quoting removed. Any mention that is not a plain allowlisted merge asks, a wrapper included.

The safe case is an allowlist, not a blocklist. The command is exactly one part. It starts
with the literal tokens `gh pr merge`. Every later token is one of: one selector (number,
branch name or pull request URL), `--merge`, `--squash`, `--rebase`, `--delete-branch`,
`--match-head-commit <sha>`, and `--repo <owner/name>`, `--repo=<owner/name>` or
`-R <owner/name>`. The command text and the hook environment do not mention GH_REPO or
GH_HOST. The repository comes from the URL selector and the repository flag, which must
agree, else from `gh repo view --json nameWithOwner` in the session directory, which honours
`gh repo set-default`. Then:

- the owner is in the organisation list,
- the repository name is no infrastructure repository,
- the pull request carries no release label.

Review verdict and CI state are rules the session follows, the hook cannot see them.

The organisation list is the constant DEFAULT_ORGANISATIONS, replaced by the comma separated
AGENT_SKILLS_MERGE_ORGANISATIONS. An infrastructure repository is a name that is, or starts
or ends with, `infra` or `infrastructure` (dash separated), plus the owner/name entries of
AGENT_SKILLS_MERGE_ASK_REPOSITORIES. Release labels are `release: ...` and `autorelease: ...`,
plus the names in AGENT_SKILLS_MERGE_RELEASE_LABELS, for a release tool whose pending label
was renamed. The local overlay sets the variables through its `env` block.

Inner timeouts: two `gh` calls of at most 10 seconds each, below the 30 second manifest timeout.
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
RELEASE_LABELS_ENV = "AGENT_SKILLS_MERGE_RELEASE_LABELS"

GH_CALL_TIMEOUT = 10

INFRASTRUCTURE_NAME = re.compile(r"(^|-)(infra|infrastructure)(-|$)")
RELEASE_LABEL = re.compile(r"^(auto)?release:")
MENTIONS_MERGE = re.compile(r"\bgh\b.*\bmerge\b|\bmerge\b.*\bgh\b")
PLAIN_WORD = re.compile(r"^[A-Za-z0-9_./:=@%+,-]+$")
SEARCH_TOOLS = {"grep", "egrep", "fgrep", "rg", "ag"}
EXPANSION_CHARS = "$`{}\\()*?[]"
WRAPPERS = {"sh", "bash", "zsh", "dash", "ksh", "eval", "xargs", "ssh"}
WRAPPERS |= {"python", "python3", "perl", "ruby", "node"}
SELECTOR_NUMBER = re.compile(r"^\d+$")
SELECTOR_BRANCH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
SELECTOR_URL = re.compile(r"^https://([A-Za-z0-9.-]+)/([\w.-]+)/([\w.-]+)/pull/\d+/?$")
REPOSITORY = re.compile(r"^([\w.-]+)/([\w.-]+)$")
SHA = re.compile(r"^[0-9a-fA-F]{7,64}$")

PLAIN_FLAGS = {"--merge", "--squash", "--rebase", "--delete-branch"}
ENVIRONMENT_NAMES = ("GH_REPO", "GH_HOST")


def split_list(value: str) -> list[str]:
    return [item.strip().lower() for item in value.split(",") if item.strip()]


def organisations() -> list[str]:
    configured = split_list(os.environ.get(ORGANISATIONS_ENV, ""))
    return configured or [item.lower() for item in DEFAULT_ORGANISATIONS]


def parse_merge(command: str) -> Optional[tuple[Optional[str], Optional[str]]]:
    """The (selector, repository) of a command that fits the allowlist, else None.

    The command must be exactly one part, `gh pr merge` first, and every later token
    allowlisted. Either element is None when the command does not give it.
    """
    if len(_common.command_parts(command)) != 1:
        return None
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if tokens[:3] != ["gh", "pr", "merge"] or command.split()[:3] != ["gh", "pr", "merge"]:
        return None

    selector: Optional[str] = None
    repository: Optional[str] = None
    index = 3
    while index < len(tokens):
        token = tokens[index]
        value: Optional[str] = None
        if token in PLAIN_FLAGS:
            index += 1
            continue
        if token in ("--repo", "-R", "--match-head-commit"):
            if index + 1 >= len(tokens):
                return None
            value = tokens[index + 1]
            index += 2
        elif token.startswith("--repo="):
            token, value = "--repo", token[len("--repo=") :]
            index += 1
        elif token.startswith("-"):
            return None
        else:
            if selector is not None:
                return None
            patterns = (SELECTOR_NUMBER, SELECTOR_BRANCH, SELECTOR_URL)
            if not any(pattern.match(token) for pattern in patterns):
                return None
            selector = token
            index += 1
            continue

        if token == "--match-head-commit":
            if not SHA.match(value):
                return None
        else:
            if not REPOSITORY.match(value) or repository not in (None, value):
                return None
            repository = value

    return selector, repository


def run_gh(args: list[str], cwd: Optional[str]) -> Optional[str]:
    """Stdout of one gh call, or None when it fails or times out."""
    try:
        result = subprocess.run(
            ["gh", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GH_CALL_TIMEOUT,
            env=os.environ.copy(),
        )
    except Exception:
        return None
    return result.stdout if result.returncode == 0 else None


def resolve_repository(
    selector: Optional[str], flag: Optional[str], cwd: Optional[str]
) -> Optional[tuple[str, str]]:
    """The lowercase (owner, name) the merge acts on, or None when it cannot be told."""
    url = SELECTOR_URL.match(selector) if selector else None
    named = REPOSITORY.match(flag) if flag else None
    if url:
        if url.group(1).lower() != "github.com":
            return None
        found = (url.group(2).lower(), url.group(3).lower())
        if named and (named.group(1).lower(), named.group(2).lower()) != found:
            return None
        return found
    if named:
        return named.group(1).lower(), named.group(2).lower()
    output = run_gh(["repo", "view", "--json", "nameWithOwner"], cwd)
    try:
        match = REPOSITORY.match(json.loads(output or "")["nameWithOwner"])
    except Exception:
        return None
    return (match.group(1).lower(), match.group(2).lower()) if match else None


def is_release_pull_request(
    selector: Optional[str], flag: Optional[str], cwd: Optional[str]
) -> bool:
    """Whether the pull request carries a release label. True when the labels cannot be
    read, so an unknown pull request asks."""
    args = ["pr", "view"]
    if selector:
        args.append(selector)
    if flag and not (selector and SELECTOR_URL.match(selector)):
        args += ["--repo", flag]
    args += ["--json", "labels"]
    output = run_gh(args, cwd)
    try:
        labels = json.loads(output or "")["labels"] or []
        names = [str(label["name"]).lower() for label in labels]
    except Exception:
        return True
    extra = split_list(os.environ.get(RELEASE_LABELS_ENV, ""))
    return any(RELEASE_LABEL.match(name) or name in extra for name in names)


def ask_reason(command: str, cwd: Optional[str]) -> Optional[str]:
    """Why the merge needs the user's yes, or None when the safe case is verified."""
    if any(name in command or name in os.environ for name in ENVIRONMENT_NAMES):
        return "The command or its environment redirects gh to another repository or host."
    parsed = parse_merge(command)
    if parsed is None:
        return "This merge is not a plain gh pr merge with allowlisted arguments."
    selector, flag = parsed

    resolved = resolve_repository(selector, flag, cwd)
    if resolved is None:
        return "The repository of this merge cannot be resolved, or two sources disagree."
    owner, name = resolved
    if owner not in organisations():
        return f"{owner}/{name} is outside the organisations that merge without confirmation."
    asked = split_list(os.environ.get(ASK_REPOSITORIES_ENV, ""))
    if INFRASTRUCTURE_NAME.search(name) or f"{owner}/{name}" in asked:
        return f"{owner}/{name} is an infrastructure repository."
    if is_release_pull_request(selector, flag, cwd):
        return "This is a release pull request, or its labels could not be read."
    return None


def _strip_quotes(word: str) -> str:
    return re.sub(r"['\"\\]", "", word)


def _is_merge_word(word: str) -> bool:
    stripped = _strip_quotes(word)
    return stripped == "merge" or stripped.endswith("/merge")


def _is_inert_quoted(word: str) -> bool:
    """Whether word is one quoted span the shell leaves as written, like a search pattern."""
    if len(word) < 2 or word[0] != word[-1] or word[0] not in "'\"":
        return False
    inner = word[1:-1]
    if word[0] in inner:
        return False
    return word[0] == "'" or not any(char in inner for char in "$`")


def _is_replace_flag(word: str) -> bool:
    """Whether word may be an rg replace flag, which copies pattern text into the output.

    Reads the word as the shell passes it, and counts a shortened long flag.
    """
    word = _strip_quotes(word)
    if word.startswith("--"):
        name = word[2:].split("=", 1)[0]
        return len(name) >= 4 and "replace".startswith(name)
    return word.startswith("-") and "r" in word


def _is_search_command(words: list[str]) -> bool:
    """Whether the part runs a bare search tool, so a quoted word after it is only a pattern."""
    if not words:
        return False
    if words[0] == "rg":
        return not any(_is_replace_flag(word) for word in words[1:])
    if words[0] in SEARCH_TOOLS:
        return True
    return words[0] == "git" and len(words) > 1 and words[1] == "grep"


def _search_exemption_holds(command: str, parts: list[str]) -> bool:
    """Whether a search tool name in command can be trusted to mean the real tool.

    It cannot when the command defines a function, which may shadow the name, or when any
    part holds a shell wrapper, which may run the output of the search as a script.
    """
    if re.search(r"\(\s*\)|\bfunction\b", command):
        return False
    return not any(_has_wrapper(_common.shell_words(part)) for part in parts)


def _has_wrapper(words: list[str]) -> bool:
    """Whether one of the words is a shell wrapper that runs its argument as a script."""
    return any(_strip_quotes(word).rsplit("/", 1)[-1] in WRAPPERS for word in words)


def _part_mentions_merge(part: str, search_exempt: bool = False) -> bool:
    """Whether the command words of one part may run `gh ... merge`.

    Looks at the first three shell words only, so a commit message, a title or a search
    pattern further right never counts. A word that is not a plain literal but may expand
    to gh asks, and so does a gh whose next two words are not plain literals. A quoted word
    stays inert only when search_exempt holds and the first word of the part is a search tool.
    """
    words = _common.shell_words(part)
    searching = search_exempt and _is_search_command(words)
    for index, word in enumerate(words[:3]):
        plain = bool(PLAIN_WORD.match(word))
        stripped = _strip_quotes(word)
        expansion = any(char in word for char in EXPANSION_CHARS)
        rest = words[index + 1 :]
        if stripped.rsplit("/", 1)[-1] == "gh":
            if not plain:
                return True
            if any(any(c in w for c in EXPANSION_CHARS) for w in rest[:2]):
                return True
            if any(_is_merge_word(w) for w in rest):
                return True
        elif (
            not plain
            and expansion
            and not any(char.isspace() for char in word)
            and not (searching and index > 0 and _is_inert_quoted(word))
        ):
            lowered = stripped.lower()
            if ("g" in lowered and "h" in lowered) or any(_is_merge_word(w) for w in rest):
                return True
    return False


def live_text(command: str) -> str:
    """command with every inert character replaced by "x", the live text kept as written.

    Single quoted text is inert. Double quoted text is inert except inside `$(...)` and
    backticks. Unquoted text, the inside of `$(...)`, `<(...)`, `(...)` and backticks is live.
    """
    out: list[str] = []
    stack = ["U"]
    index = 0
    while index < len(command):
        char = command[index]
        top = stack[-1]
        nxt = command[index + 1 : index + 2]
        if top == "S":
            out.append("x")
            if char == "'":
                stack.pop()
        elif char == "\\":
            out.append("xx")
            index += 1
        elif top == "D" and char == '"':
            out.append("x")
            stack.pop()
        elif char == "`":
            out.append("`")
            if top == "B":
                stack.pop()
            else:
                stack.append("B")
        elif char == "$" and nxt == "(" or char in "<>" and nxt == "(" and top != "D":
            out.append(char + "(")
            stack.append("P")
            index += 1
        elif top == "D":
            out.append("x")
        elif char == "'":
            out.append("x")
            stack.append("S")
        elif char == '"':
            out.append("x")
            stack.append("D")
        elif char == "(":
            out.append("(")
            stack.append("P")
        elif char == ")" and top == "P":
            out.append(")")
            stack.pop()
        else:
            out.append(char)
        index += 1
    return "".join(out)


GH_WORD = re.compile(r"(?:^|(?<=[\s(`;|&]))gh(?=\s)")
SEPARATORS = re.compile(r"[;|&)`\n]")


def text_mentions_merge(command: str) -> bool:
    """Whether the live text holds `gh`, then a `pr` word, then a `merge` word as a command.

    `gh` must stand alone after the start, whitespace, `(`, a backtick, `;`, `|` or `&`, so
    a path or an assignment value is no command. The words run to the next separator.
    """
    text = live_text(command)
    for match in GH_WORD.finditer(text):
        words = SEPARATORS.split(text[match.end() :], maxsplit=1)[0].split()
        if "pr" in words and "merge" in words[words.index("pr") + 1 :]:
            return True
    return False


def mentions_merge(command: str) -> bool:
    """Whether command may run a merge, decided on the live text and the shell structure.

    Backslash newline pairs go first. The live text is scanned for a standalone gh, then pr,
    then merge, wherever it stands, so wrappers like sudo, nice and timeout, assignments and
    substitutions are covered. Each part is also judged on its command words, for spellings
    that hide gh or merge in an expansion. A shell wrapper (`sh`, `bash`, `eval`, `xargs`, a
    pipe into a shell) hides a script in its argument, so a command with one is matched on its
    text with the quoting removed.
    """
    command = command.replace("\\\n", "")
    if text_mentions_merge(command):
        return True
    parts = _common.command_parts(command)
    for part in parts:
        words = _common.shell_words(part)[:3]
        if _has_wrapper(words) and MENTIONS_MERGE.search(_strip_quotes(command)):
            return True
    exempt = _search_exemption_holds(command, parts)
    return any(_part_mentions_merge(part, exempt) for part in parts)


def main() -> int:
    payload = _common.read_payload()
    command = (payload.get("tool_input") or {}).get("command") or ""
    if not mentions_merge(command):
        return _common.emit_empty()
    try:
        reason = ask_reason(command, payload.get("cwd") or None)
        if not reason:
            return _common.allow(
                EVENT, "Merge inside the organisation, no release or infrastructure."
            )
    except Exception:
        reason = "The merge check failed."
    return _common.ask(EVENT, f"{reason} A merge here needs an explicit yes from the user.")


if __name__ == "__main__":
    sys.exit(_common.run_main(main))
