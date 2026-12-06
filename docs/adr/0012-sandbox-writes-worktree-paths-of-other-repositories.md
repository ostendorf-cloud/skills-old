# 0012 The sandbox may write the worktree paths of every repository under Code

Status: accepted
Date: 2026-12-06

## Context

- Sessions and agents cannot remove or prune a worktree of another repository (issues 380 and 381).
  Sessions started in a parent directory cannot clean up at all. The owner raised this several times.
- Measured in a session started in the skills repository: `touch` of a file in the parent directory
  of the repository fails with `Operation not permitted`. The sandbox writes only below the
  session start directory and the paths in `sandbox.filesystem.allowWrite`.
- Measured in the same session: `git worktree add`, `rm -rf` of the worktree directory and
  `git worktree prune` all succeed in a throwaway repository under the scratchpad, which is
  writable. A stale entry is therefore not the cause. The write scope is.
- `git worktree` already sits in the `allow` list, so the permission rules do not block it.
- 90 linked worktrees exist in 18 repositories under `~/Code` at the time of writing.

## Decision drivers

- A session cleans up worktrees without the owner running commands in a terminal.
- The widening stays as narrow as the task needs.

## Options considered

- Hand the commands to the owner, who runs them outside the sandbox. Works once, blocks every
  later cleanup.
- Clean up per repository only. No settings change, sessions in a parent directory stay excluded.
- Allow `~/Code/*/*/*/.git/worktrees` and `~/Code/*/*/*/.claude/worktrees`. Chosen by the owner.
- Allow `~/Code/*/*/*/.git`. Rejected: it would include refs, config and hooks of every repository.

## Decision

- `sandbox.filesystem.allowWrite` in `settings/claude.json` gets the two paths above. The CI
  profile gets nothing, CI works in one repository.
- `git worktree remove` and `git worktree prune` can then write the administrative directory and
  delete the checkout of a worktree in any repository under `~/Code/<host>/<owner>/<repo>`.

## Consequences

- A session can now read and change the worktree checkouts and the worktree metadata of every
  repository under that layout, not only its own. A worktree checkout holds source files, so an
  agent could edit a file in another repository's worktree. Branch refs, config and hooks of
  those repositories stay outside the scope.
- `git branch -d` of a branch in another repository writes below `.git/refs` and `.git/logs`.
  That is not covered. The branch of a removed worktree stays until a session in that repository
  or the owner deletes it.
- Not verified, because the change applies only after `task install` and a new session:
  - Whether `*` matches exactly one path segment in `allowWrite`.
  - Whether a built in protection of `.git` still blocks a write below `.git/worktrees`.
  - Whether `git worktree remove` of a worktree that holds a `.claude/settings.json` passes the
    protected paths of the sandbox.
- The change is live after `task install` and a new session. Issues 380 and 381 stay open until a
  session started outside the repository removes a worktree of another one.
