# 0010 One hook asks before a merge outside its scope

Status: accepted, supersedes 0001 in part
Date: 2026-12-06

## Context

- 0001 says a hook never returns `ask`. Prompts come only from `permissions.ask`.
- The owner decided on 2026-12-06 that a merge in the organisation needs no confirmation after
  an `approve` verdict and green CI. A static `ask` entry for `gh pr merge` cannot tell scope.
- Release pull requests, the infrastructure repository and other organisations keep the yes.

## Decision

- A hook may return `ask` when its manifest entry has `"decision": "ask"`.
- Only `merge-scope` asks. It asks for what a prefix rule cannot judge: the repository and the
  labels of a pull request.
- Every other hook still denies or adds context.
- The hook fails safe. `gh pr merge` has no `allow` and no `ask` rule in settings. The hook
  returns `allow` only for one plain `gh pr merge` whose every token is allowlisted and whose
  repository it verified. It returns `ask` for every other command that may run a merge.
- A crash or a timeout of the hook blocks the call through `onFailure: block`. An exception
  after the command is read asks. The auto mode classifier is a second line of defence only.
- Documentation read on 2026-12-06. The hooks page: "`allow` skips the permission prompt" and
  "Deny and ask rules are still evaluated regardless of what the hook returns". The permissions
  page: "a matching ask rule still prompts even when the hook returned `allow` or `ask`". The
  hooks page also says a timed out PreToolUse hook "doesn't block the tool call".
- The CI profile keeps `gh pr merge` in `deny`, which a hook `allow` cannot override.
- The CI profile runs in `dontAsk`, where anything that would prompt is denied. A hook `ask`
  for a merge is therefore a deny there, and the profile denies the merge anyway. Commands
  that only name `gh` and `merge` in text stay silent, so an unattended run still commits a
  message or opens a pull request titled with "merge".
- The hook decides on shell structure. It looks at the first three words of each part and at
  the argument of a shell wrapper, not at the whole text.

## Consequences

- An unattended run reaches a prompt only for a merge outside the covered scope.
- A new asking hook needs its own decision record.
