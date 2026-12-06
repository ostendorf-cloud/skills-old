# 0011 A hook allows a rebase and a reset in a worktree

Status: accepted, extends 0010 and amends 0001
Date: 2026-12-06

## Context

- An implementer must resolve a conflict on its own pushed branch with `git rebase origin/main`
  or `git reset --hard`. The auto mode classifier denied this inconsistently (issue 373).
- A static `Bash(...)` rule cannot see the branch, so it would also allow the command on the
  default branch. `git rebase:*` is already in `allow`, `git reset` has no rule.
- The owner chose a PreToolUse hook over an `autoMode` entry on 2026-12-06.

## Decision

- The `worktree-rebase` hook returns `allow` for `git rebase origin/<default>`,
  `git rebase --signoff origin/<default>` and `git reset --hard`, each as the whole command.
- Only in a linked worktree whose real path holds `/.claude/worktrees/`, on a branch that is
  not the default branch and not a detached HEAD.
- On the default branch, in any checkout, it denies the same three forms. `git rebase:*` is a
  static `allow`, so only the hook can stop a rebase there. A detached HEAD is not the
  default branch.
- The allow needs `origin/HEAD` to resolve. When it is unset the default branch is a guess,
  so the hook stays silent and the existing rules decide. The deny uses the guess.
- Everywhere else it prints `{}`. No setting changes, so no existing deny or ask is weakened.
  A deny rule or another hook's deny still wins over its `allow`.
- Pushes and force pushes stay out of scope. The orchestrator pushes.

## Consequences

- Extends 0010: a second hook returns `allow`, `decision` in the manifest is `allow`.
- Not verified: whether a hook `allow` also skips the auto mode classifier. The hooks page says
  `allow` skips the permission prompt. The classifier stays a second line of defence.
