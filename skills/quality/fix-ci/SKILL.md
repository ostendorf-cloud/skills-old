---
name: fix-ci
description: "Reads a failing GitHub Actions run with the CLI, reproduces the failure locally with the same task target and tool versions, and fixes the cause instead of retrying the job. Use when a check is red, CI behaves differently than local, or someone asks to fix CI."
---

# Fix CI

Find the real cause of a failing run and fix it, instead of rerunning the job.

## When to use

- A pull request check or a scheduled workflow is failing.
- A workflow passes locally but fails in Actions, or the other way round.

## Steps

1. Identify the run: `gh run list` for the branch, then `gh run view <id> --log-failed`.
   Read the first error, not the last line of output.
   Whether a commit's checks run, passed or failed is read from
   `gh api repos/<owner>/<repo>/commits/<sha>/check-runs`, or `gh pr checks <number>` for a
   pull request.
   `gh pr checks` can fail with a GraphQL server error. Read the check-runs endpoint instead.
   A runs listing filtered by branch can stay empty for minutes while checks run. Never read
   it as absence of CI.
   Call `gh` once per command, never inside a shell loop: several calls in a loop can fail
   reading gh's own configuration, which looks like a permission problem.
   Retry a transient dial error once.
   A pull request head carries several workflow runs, so a single run never proves all checks
   are done. Read `gh pr checks <number> --json name,bucket` and judge by the buckets, never by
   the exit code. `gh pr checks` exits 8 while checks are pending, seen in the sandbox and
   documented in `gh pr checks --help`.
   A bucket still `pending`: wait with one background command,
   `gh pr checks <number> --watch`, then read the buckets again and ignore its exit code.
   `--watch` can return at once while the checks are not yet registered. Read
   `gh pr checks <number>` once more and confirm every check passed on the head sha. A watch
   that returned within seconds of a push is repeated until the list is not empty.
   Other skills cite this step for the wait rule.
2. Classify the failure before touching anything: a real defect, an environment
   difference (tool version, missing dependency, platform, locale, timezone), a flake
   (timing, network, ordering, shared state), or infrastructure (rate limit, outage,
   expired credential, missing permission).
3. Reproduce locally with the same task target the workflow runs and the same tool
   versions pinned in `mise.toml`. A workflow step that does not exist locally is the
   first thing to fix.
4. Fix the cause: a defect gets fixed in code or test; an environment difference gets
   pinned so the workflow and local tooling match; a flake gets made deterministic,
   never wrapped in a retry; an infrastructure issue gets its credential or permission
   fixed.
5. Never rerun a job hoping it passes. A rerun is only for a confirmed infrastructure
   outage, and that reason is stated.
6. Push the fix, then `gh run rerun --failed` to rerun the corrected run, or watch the
   new run the push triggers. Report the outcome.
7. If the same failure happened before, propose a durable fix: a pinned version, a
   cache, or a new `conformance-checks` rule.

## Guardrails

- Failing job and first error identified from the logs, not guessed.
- Failure classified before anything changes.
- Reproduced locally with the same command and tool versions, or the gap named.
- Cause fixed, never retried blindly and never loosened to pass.
- Run verified green afterwards with `gh run rerun --failed` after the push.
- A recurring failure turned into a durable fix.

## Sandbox limits

- `task check` cannot finish in a sandboxed session when the repository has a Go module
  (`proxy.golang.org` is blocked) or a frontend (the pnpm store lock is not writable).
- That reproduces on an unmodified checkout. It is an environment limit, never evidence about a
  change, and never worth investigating per repository.
- `mise x` and `mise exec` provision every pinned tool before running anything, so one tool
  the sandbox cannot fetch blocks every target. They work when every pinned tool is installed.
  Otherwise run the mise-pinned binary directly. `mise which <binary>` prints its path.
  Both commands are laptop only, the CI profile allows neither.
- A review cannot run a `task` target that stays blocked after the `HOME` route below. It runs
  the underlying tool of each target directly, for example `markdownlint-cli2` or `swift test`,
  and reads the CI result on the head commit.
- The report lists each blocked `task` target as not run, with the reason, and the substitute
  that ran.
- A Taskfile with a remote include writes its cache under the user cache directory, which the
  sandbox blocks. Create `$TMPDIR/home` and point `HOME` at it for that one call:
  `HOME="$TMPDIR/home" task --trusted-hosts github.com <target>`.
- `--remote-cache-dir` does not help for a git include: task 3.54.0 still writes
  `task-git-repos` under the user cache directory.
- When `task` cannot run at all, run the commands of the target from `Taskfile.yaml` directly,
  with the mise-pinned binary, through `mise exec` only when every pinned tool is installed. Report
  the target as not run and name the substitute.
- `go get` runs alone from the module directory, because a `mise` wrapper keeps it inside the
  sandbox. It may move to the background. Wait for its notice.
- CI is the proof for a target that cannot run locally. The pull request lists it as not run.
- A Go module missing from the cache fails with `x509: OSStatus -26276`. Never edit `go.mod` or
  `go.sum` to match the cache. No session uses an offline `-modfile`.
  A package that needs no uncached module still runs. CI proves the rest.
- Run on macOS with task 3.54.0: `task --list` through the `HOME` route. No target was run
  through it. `HOME` also hides mise trust state, so a target through it fails with a mise
  trust error. Other platforms and `XDG_CACHE_HOME` are unverified.

## References

- `lint` and `test` for the checks CI actually runs.
- `testing-conventions` for the environment rule behind many first-run-only failures.
