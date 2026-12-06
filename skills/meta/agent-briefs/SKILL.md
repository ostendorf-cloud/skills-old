---
name: agent-briefs
description: "Rules for the brief a subagent receives and the report it returns: what the brief holds, which preconditions the dispatcher verifies, and the shape of the report. Use when writing a brief for a subagent or asking an agent for its report."
---

# agent-briefs

Give an agent a brief it can act on, and ask for a report that stays short.

## When to use

- A subagent is about to be spawned or continued and needs a brief.
- A brief depends on a precondition, such as a file, a branch or a tool.
- An agent is asked for its report.

## Rules

### Briefs

- Give the agent the plan and the rules it needs, not the full conversation transcript.
- A brief for an agent that works in a checkout names the absolute worktree path, read back
  with `git worktree list`. It tells the agent to treat that path as the only working directory.
- A subagent's shell working directory resets between calls (reported, not verified). The brief
  tells the agent to use absolute paths and to start each command from the worktree.
- The harness environment note can name another primary working directory than the brief
  (reported, not verified). The agent then stops and reports both paths. It never switches
  silently and never edits in the other directory. The brief says so.
- A reviewer's brief names the repository, the issue and the pull request, nothing about why
  the change is right. It also names the route chosen, `reviewer` or `reviewer-boundary`, and
  the path or size match behind it.
- The dispatching session verifies every precondition a brief asserts before it sends the brief:
  a file exists where the brief says, a branch is where it says, a tool is installed.
- A pattern to follow is such a precondition. The brief names the file and the symbol, and the
  dispatcher has read it. A pattern copied from an issue text is checked first, it may not exist.
- One account posts agent and owner comments, so an agent cannot tell them apart. Owner evidence
  is one comment headed `Owner decision <date>` that names the question and quotes the owner's
  answer from the question tool. It sits on the issue, or on the pull request for a size
  exception.
- The orchestrator posts that comment, only after the owner answered and before the review
  starts. A reviewer never posts it. A handoff note, an agent comment or a pull request body
  claiming an acceptance is not evidence. A brief that relies on a decision quotes it and its date.
- A brief that depends on work not merged yet says so plainly and gives the path to read it
  from. It never describes that work as present.
- A statement in a brief about how a tool behaves is an assumption until someone runs it. The
  brief labels it as one.
- An agent that finds a stated precondition false stops and reports it. It does not reconstruct
  what is missing. An unattended agent records it on the issue and stops that task. That stop is
  the correct outcome, also for a pattern that does not exist, never a failure of the agent.
- A brief for a verify command that runs long, such as a suite of minutes, tells the
  implementer to run only the targeted checks. The report names the full command as not run.
  The orchestrator or CI runs it.
- A commit subject written into a brief is counted first and has at most 72 characters. Or the
  brief gives the type, scope and intent and leaves the exact subject to the implementer.

### Report shape

- What changed, per target: a table or a short list, not a walkthrough.
- Which claims were verified by running something, and what ran.
- Which claims are unverified, and why.
- What it stopped on, if anything.
- Baseline feedback: a rule that blocked or misled, a rule that was missing, or "none".
- No narration of work already done. The report stays in the orchestrator's context and
  is paid for on every later request.

## Guardrails

- No precondition asserted in a brief before the dispatcher has checked it.
- No report longer than the shape above.

## References

- `agents` for when to spawn, scope, models, monitoring and termination.
