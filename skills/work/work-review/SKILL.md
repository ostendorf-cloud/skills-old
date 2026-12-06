---
name: work-review
description: "Reviews the pull request of one issue in review requested as a fresh independent agent, posts the verdict and routes the label to done, changes requested, needs human or blocked. Use when asked to review, check or sign off the AI implementation of an issue."
context: fork
agent: reviewer
disallowed-tools:
  - AskUserQuestion
---

# work-review

Judge one pushed pull request as a different agent than the one that built it.

## When to use

- Start: `ai: review requested` or `ai: ready`, pull request open. Else report it, move no label.
- Loading starts no review. Without repository, issue and pull request, read or asked, none starts.

## Independence

- Independent: the review runs in a `reviewer` or `reviewer-boundary` agent that never saw the
  implementation, from a brief naming only repository, issue and pull request.
- Not independent: a session that wrote or supervised the code. Never `done` through it, step 13.
- Boundary paths, from `gh pr diff <number> --name-only`, pick `reviewer-boundary`: `hooks/`,
  `rules/`, `agents/`, `settings/`, CI workflows and actions, release configuration, secret,
  token or authentication code, network exposure, or more than 800 changed lines outside lock
  and generated files. A `reviewer` that finds a match posts no verdict and reports `boundary`.
- Token code handles a credential value. A refusal audit hook is token code only if it does.

## Steps

1. Pick the issue: the one named, or the highest priority issue in `review requested`.
2. Boundary review: move the label to `reviewing` when configured, else `ai: working` stands.
3. Read the issue body, its `## Plan`, the diff and every pull request review thread through
   `gh api graphql` (`reviewThreads`: `isResolved`, comment bodies). A rework round starts here.
4. Read CI from `gh pr checks <number>` or the commit's check-runs via `gh api`, never a branch
   filtered runs list. One `gh` per command. A `## Verification` naming no commit is unverified.
   A check still pending: post no verdict, keep the label, report it and stop. The orchestrator
   waits as `fix-ci` step 1 describes, with one background call, and continues this reviewer.
   `in_progress` with `conclusion: success` and `completed_at` set, unchanged over two reads, is
   pending too: the orchestrator reruns the job and waits. `changes requested` does not wait.
5. Run config `verify` against the pushed branch, unless a CI job ran each of its targets green
   on the head commit. The verdict then names those jobs. A target without a job: run verify.
   `task` blocked by the sandbox: follow the substitute and report rule in `fix-ci`.
6. Judge in order: does the diff meet the acceptance criteria, is it correct and safe, does it
   need a human. Formatting, naming taste and wording belong to the linters and are no finding.
   Check `Closes #N` in the body and commit messages against the acceptance criteria, open owner
   decisions and named follow-ups, a reopened issue included. A mismatch is a `Should` finding.
7. Decide the verdict: `approve`, `changes requested`, `needs human` or `blocked`; nits alone
   are `approve`, named in the verdict for the orchestrator to fix in the same pull request or
   drop. A sound change that conflicts with the issue's Out of scope is `needs human`, unless
   owner evidence on the issue accepts it, see Guardrails.
8. For every open thread from step 3, decide whether its finding is fixed. Resolve the fixed
   ones, one GraphQL `resolveReviewThread` mutation each, before the new verdict. A finding that
   still stands keeps its thread open and is restated in this round's verdict, not a second one.
9. The author differs from this review's identity, or `review.token` names a variable holding
   a reviewer's token: post a formal review, `POST /repos/{owner}/{repo}/pulls/{number}/reviews`
   via `gh api`: `event` from the verdict, `commit_id` the full 40 character head SHA (a short
   SHA fails with 422), `body`, `comments` one per finding `{path, line, side: "RIGHT", body:
   "<Blocker|Should|Nit>: <problem and fix>"}`. This is the verdict.
10. Config `review.token` unset, or the author is this review's own identity: GitHub refuses the
    review call. Post with `gh pr comment`: first line `Verdict: <verdict>`, then findings
    grouped `Blocker`, `Should`, `Nit`, each with file, line and a fix. Report the route. No
    linked issue: this route only, no label move, no `gh pr ready`, the session decides.
11. A finding's line outside every diff hunk: anchor the comment at the nearest changed line in
    that file and name the real location in its body. None there: use the top level body.
12. Verdict approve, independent per Independence: mark the pull request ready (`gh pr ready`).
    It closes its issues by default: move each label to `done`. Whoever moves the label also runs
    `gh pr ready`. A brief that keeps the routing with the orchestrator means the reviewer runs
    neither, and the report names that. A body saying `Part of #N` leaves the issue open: label
    `ready` when agent work is left, else `needs human`, and comment what is left.
13. Approve, not independent: as step 15, `needs human`. The report names approve as the judgment.
14. Verdict changes requested or blocked: move each label to `changes requested` or `blocked`,
    never undo `ready`, and end the verdict with a line naming the `implement` skill as next step.
15. Verdict needs human, or config `work.reviewRounds` is set and the round count reaches it:
    move each label to `needs human`. The round count is this skill's own verdict comments and
    formal reviews on the pull request, the one just posted included. Unset means no limit.
16. Label now `needs human`: run `gh pr ready` when the `pr` skill's ready condition holds and
    only a human decision is left, otherwise (should findings included) leave it a draft.
17. Never merge. Never approve a pull request implemented in this session, formal review included.

## Guardrails

- Review only: no edit to the code under review, no commit of its own, no merge.
- A reviewer may write a throwaway probe to settle a claim it cannot settle by reading, or clone
  a head to read it. Each is a file of its own, never the code under review, never committed,
  staged or pushed, deleted in the same task, the worktree left as found. A probe that starts
  no process, itself or through the code it calls, may be a temporary test file there. One
  that executes command shapes or real git behaviour follows the baseline probe rule. For an old
  file version, add a detached investigation worktree at its sha (`worktree`), removed in-task.
- A claim settled only by reading is named unverified in the verdict, with what it rests on,
  whether or not running it was attempted. `kubeconform` not run here is one: read its CI job.
- A re-review continues the first reviewer, see `agents`. It judges the finding list, then reads
  the new commits for what they introduce, no full review of unchanged parts. The brief names
  the old and the new head sha and the worktree path. The reviewer stops unless the new sha is
  the pull request's `headRefOid`. It clones that path into an empty temporary directory
  outside every repository, reads there only if `git rev-parse HEAD` is that sha, and takes the
  diff from `gh pr diff`: a clone's `origin/main` may be stale.
- A rewritten history is compared by content. The dispatcher runs `git cat-file -e <old>` in the
  worktree path and puts the result in the brief: a fresh clone lacks an unreachable old sha.
  Present: `git range-diff <base>..<old> <base>..<new>` in that worktree. Else `gh api
  repos/<owner>/<repo>/compare/<old>...<new>`. The report names the comparison used.
- Owner evidence is the issue body or a dated comment on the issue, such as the `Owner decision
  <date>` one of `agent-briefs`, never a handoff note, agent comment or pull request body.
  A decision in neither counts as not given: a size exception is unverified, never a block.
  A decision only in a pull request or an ADR is a `Should` finding, fix: record it on the
  issue. So is a criterion overridden only in a comment, fix: edit the issue body.
- `done` is a real acceptance, only through an independent review. Unsure: `needs human`. A
  round cap, when set, is a floor for a human decision, never a way to wave through work.
- The head's own CI result decides, not a `## Verification` claim. Every verdict, both paths: first
  line `Verdict: <verdict>`, second paragraph the full head SHA it covers and the CI result on it.
- A formal review or a `gh pr comment`, never both, for the same round's verdict. Resolving a
  thread never substitutes for stating whether its finding passed in the new verdict.
- A "does this write happen" finding is verified by counting the write at its source (reflog entry,
  call count on a fake, log line), never by comparing state: an identical write changes nothing.
- `review.token`'s value is read into `GH_TOKEN` for the review call only, never printed or logged.

## Config

Reads `.agent-skills.json` through the snippet in `~/.claude/skills/README.md`.

- `work.reviewRounds`: review rounds before escalating to `needs human`. Default unset, no limit.
- `models.review`, `models.reviewBoundary`: override the agent's model, default `sonnet`, `opus`.
- `labels.reviewing`, `.ready`, `.done`, `.changesRequested`, `.needsHuman`, `.blocked`: defaults
  in `~/.claude/skills/README.md`. Move a label per issue with its snippet: one `ai:` label remains.
- `review.token`: environment variable holding a token of the review app, see the Apps section
  of `github-as-code`. Default: unset, the verdict stands as a comment.
- `verify`: command that proves a change is good.
