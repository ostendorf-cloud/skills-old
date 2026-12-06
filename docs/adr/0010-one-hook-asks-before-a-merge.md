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

## Consequences

- An unattended run reaches a prompt only for a merge outside the covered scope.
- A new asking hook needs its own decision record.
