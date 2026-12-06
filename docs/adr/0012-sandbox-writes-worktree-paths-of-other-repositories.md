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
  writable. In a writable repository a stale entry is not the problem. Across repositories the
  write scope is.
- Issue 380 recorded that `touch` and `rm` inside `.git/worktrees` succeeded and only the removal
  of the entry directory failed. Issue 381 suspects `.claude/.cc-writes`. Neither denied path is
  named. This change may not fix those recordings.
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

- A session can now write the worktree checkouts and the worktree metadata of every repository
  under that layout, not only its own.
- A worktree checkout holds source files and its own `.claude` directory with settings, hooks,
  skills and instruction files. `.git/worktrees/<name>` holds the per worktree git metadata. A
  session in one repository could plant files there that git, or an agent session started in
  that worktree, loads later.
- Removing a worktree needs write access to the same paths, so no deny entry can close this
  without blocking the removal. The scope is accepted or the entries are dropped.
- Branch refs, the shared git config and the shared hooks directory of those repositories stay
  outside the scope.
- `git branch -d` of a branch in another repository writes below `.git/refs` and `.git/logs`.
  That is not covered. The branch of a removed worktree stays until a session in that repository
  or the owner deletes it.
- Not verified, because the change applies only after `task install` and a new session:
  - Whether `*` matches exactly one path segment in `allowWrite`.
  - Whether a built in protection of `.git` still blocks a write below `.git/worktrees`.
  - Whether `git worktree remove` of a worktree that holds a `.claude/settings.json` passes the
    protected paths of the sandbox.
- Measured 2026-12-06 after the change was installed (issue 437): a glob entry matches only the
  directory itself, not its children. In a peer repository `touch .git/worktrees` and
  `touch .claude/worktrees` succeed, while `mkdir`, `touch` and `rmdir` of an entry below them
  fail with `Operation not permitted`. The two globs therefore get a `/**` twin each. The
  settings reference lists `**` as working on macOS. The `/**` entries are not yet measured and
  need `task install` and a new session.
  - Not measured: that a literal path entry covers its children. It is the usual behaviour.
  - Not explained by this cause: the wishlist report on issue 437, where `touch` and `rm` of a
    file inside a stale entry succeeded and only the removal of the entry directory failed. This
    change may not be the whole fix. Issue 437 stays open until a removal works after the install.
- The change is live after `task install` and a new session. Issues 380 and 381 stay open until a
  session started outside the repository removes a worktree of another one.
