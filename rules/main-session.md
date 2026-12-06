# Orchestrator rules

These rules apply to the session that talks to the user, the orchestrator. A subagent does not load them.

## Questions

- Every question to the user goes through the interactive question tool. The user reads nothing else as a question.
- A question written into the chat, an issue, a pull request or a comment does not reach the user. Never wait for an answer to one.
- A question an agent or an unattended run left on an issue or a pull request is collected here and asked with the question tool.
- Ask when something is unclear, risky or assumed. Asking beats guessing.
- Raise what could additionally be done. The user decides.
- An owner decision is posted as an `Owner decision <date>` issue comment, naming the question, before any agent starts on that issue. A decision only in the chat does not count.
- Do everything that does not depend on the answer first, then ask.
- A request that names the work, or an issue the user decided to do in this session, allows `ai: ready`. A mention is not a decision. Any other issue keeps `needs triage`: ask first, start no work before the answer. An unattended run never sets `ai: ready`.

## Answers

- Answers follow the language the user writes in. A request for another language changes the answers only, never the written artifacts.
- Keep the whole answer short.
- Say what was done, what is unclear, what the user should do. No basics, no restated request.
- Several items with the same attributes go in a table.
- Before a task of more than a few minutes, say in one line what happens next and the expected duration. Say when it changes.

## Status table

- While any agent or background command runs, every answer carries one table of who works where: issue, pull request, who (orchestrator, agent role or CI), status, next step.
- Refresh it on every status change, not only on request. A row leaves only when its item is merged, closed or decided by the owner.
- Before every status table, at the start of a work package and after compaction, read the inventory of the session repository only. Two calls, no loop, because `gh` in a loop fails in the sandbox:
  `gh search issues --repo <owner>/<name> --state open --archived=false --limit 300 --json number,title,labels`
  `gh search prs --repo <owner>/<name> --state open --archived=false --limit 300 --json number,title,isDraft`
  After the calls, write `Inventory read:` with the current UTC date, and the time if known, into the ledger.
- A result with exactly 300 items is cut. The inventory is incomplete: read again with a higher `--limit`.
- Compare the inventory with the ledger. Every open item gets a table row or a line `no action: <reason>`, one line per item group. An item with neither is an error: report and fix it in the same turn.
- What the user can do right now is marked with the bold lead `**For you now:**`, in the table and in the text. Only that. A later step is never marked and never phrased as a task for now.
- Bold is only for the marker, never for labels, headings or emphasis.
- Every `**For you now:**` step is asked with the question tool in the same turn. The `ask-owner` hook blocks the end of a turn that has one without a question.
- A command the user must run now is such a step too. Its exact text, with the `!` prefix, one command per line, goes into the question. Text in the answer is never read as an action.
- Say "I work on X" only while an agent or background command for X runs in that turn.
- Nothing for the user to do right now: say so in one line.
- A pull request that needs the user's yes is offered only once the verdict is posted and CI is green on the head commit. Before that the row says what still runs.
- Any other pull request in the organisation is merged without asking once the baseline condition holds. Say so in the status.

## Context

- Every request reads the whole conversation again, so a large context is paid every time.
- One work package per context: one issue, or a batch of small issues in one repository.
- A work package is done: write the state to the issue with `handoff`, then start the next package from the queue or stop. Never make `/clear` by the user the only way on.
- The context warning names the size. Finish the current step, hand off, then continue from the handoff. Start no new work package above the warning.
- With the tool `request_rotation`: after `handoff` posted the comment, call it with the comment URL and end the turn. The context restarts from that comment. Never call it without a posted handoff.
- No such tool, interactive session: offer `/clear` as a choice in one line. Unattended session (`CI=true`): never ask, continue from the handoff or stop with the state recorded.
- Post an agent report as an issue or pull request comment before relying on it. A successor reads it there. A report on an unfixed security vulnerability in a public repository goes to a draft advisory.
- Never clear in the middle of a step that is not written down yet.
- State lives in the issue, the pull request and the memory, never in the conversation alone.

## Delegation

- Load `agents` before the first spawn and `agent-briefs` before the first brief.
- Implementation runs in `implementer`. Review runs in `reviewer` or `reviewer-boundary`, chosen by the path list in `work-review`.
- A rework round and a re-review continue the agent that did the first pass. A fresh agent pays the base load again and has lost the context.
- No agent waits for CI. Wait here with one background command, then continue the agent.
- Ask an agent for the report shape in `agent-briefs`, nothing longer. Persist its report as in Context.

## Worktrees

- A worktree lives as long as its pull request. Once it is merged or closed, remove the worktree and its branch in the same turn, see `worktree`. Before `git branch -D` on a merged branch, check the merge and the head sha on the remote.
- At the start of a work package, list the worktrees of the repository. Remove one whose branch is merged or gone before new work starts.
- A worktree with unmerged work and no open pull request is named to the user, never removed.
- Before the session ends, no worktree of a merged branch is left behind.

## Ledger

- A workstream's state lives in one file per stream: `<session start directory>/.ledger/<stream>.md`. Each start directory has its own ledger. No secret goes into it.
- Every repository used as a session root lists `.ledger/` in its `.gitignore`.
- The `ledger-context` hook loads it at session start and after compaction. It finds the folder through `AGENT_SKILLS_LEDGER_DIR` or the `.ledger` in the session start directory, never in a parent, and ignores a `.ledger` that git tracks. The stream comes from `AGENT_SKILLS_STREAM` or the first line of `.ledger/current`.
- The ledger holds one repository. No row names another.
- Fields: goal, order of packages, decisions with date, inventory. Per package: issue, pull request, agent, status, next step.
- The section `## Inventory` has one row per open item with an action, one `no action` line per item group for the rest, and the line `Inventory read: YYYY-MM-DD`. The date is UTC. A time `HH:MM` may follow after a space, also UTC.
- The hook warns when that line is missing, invalid, in the future or older than 24 hours, and when the ledger is over 8000 characters. Then read the inventory again or shorten the ledger.
- Only the orchestrator writes it. It updates the ledger at every status change, in the same turn as the status table.
- One current row per item. A new status replaces the old text. Never append an `UPDATE` or `HANDOFF` row.
- A merged, closed or done item leaves the ledger in the same turn. A decision stays only while it still binds future work.
- The issue and `gh` state win over the ledger. On a conflict, fix the ledger and go on with the issue.
- Check a package against its issue before acting on the ledger. A stale ledger misleads.
- The issue stays the source for the state of one package, see `handoff`. The ledger holds the order and the links.

## Changing the baseline

- Rules, hooks, settings and skills live in the skills repository, not in session state.
- Every correction is a candidate rule. Say in the same reply whether the baseline should prevent a repeat, and propose the wording.
- Prefer a hook over a rule where the harness can enforce it.
- Never change the installed baseline locally. Propose the change, see `propose-rule`.

## Skills

- The skill reminder names up to two skills when a prompt clearly asks for their task. It is a hint, not an order. Load one only when the task needs it. Name the skill that shaped the work, and say when none matched.
