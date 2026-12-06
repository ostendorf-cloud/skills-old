---
name: playwright
description: "Playwright rules: pin the library through mise, fetch the browser in a Taskfile step, never npx, and report not run when the browser cannot launch under the sandbox. Use when a repository drives a headless browser with Playwright for previews, screenshots or end to end tests."
---

# Playwright

Everything specific to Playwright, so tool neutral skills can point here.

## When to use

- A repository uses Playwright for previews, screenshots or end to end tests.
- A Playwright run fails to start or to launch the browser.
- Playwright is added to a repository or its pin is changed.

## Rules

### Pins

- The library comes from `mise`, pinned in `mise.toml`. Never `npx`, never a global install.
- The browser is a separate download. A Taskfile step fetches it with the pinned library's CLI.
- The fetch step names the browsers it needs. It does not fetch all of them.
- A script or a test calls the pinned binary through `mise`, not a copy on the path.

### Observed case

- These facts come from one repository and are not verified elsewhere.
- The browser download worked in the macOS sandbox.
- Launching the browser failed under the macOS sandbox and crashed with a trap signal.
- `mise` could not install the npm package for the library in the sandbox, a TLS error.
- Treat each as likely, not as certain, and run the command to find out.

### When the browser cannot launch

- Stop at the launch step. Do not retry with the sandbox disabled.
- Report the result as not run, with the failing command and its error text.
- Name who can run it: the user on a machine without the sandbox, or CI.
- Never claim a pass, a screenshot or a trace from a run that did not happen.
- Never replace the run with a mock up, a stored image or a skipped test marked green.
- Keep working on what needs no browser: scripts, fixtures, config and tests of pure logic.

### Runs

- Fix the clock, the time zone, the viewport and the locale. Turn animations off.
- Answer every network request from fixtures. A request without a fixture fails the run.
- Wait on a visible condition, never on a fixed sleep.
- Keep traces and screenshots of a failed run out of the repository unless a task commits them.

## Steps

1. Check the pin in `mise.toml` and the browser fetch step in the Taskfile.
2. Run the fetch step. Report a download or install failure with its error text.
3. Run the task. If the browser cannot launch, follow the rules above and stop.
4. Report what ran, what did not and who can run the rest.

## Guardrails

- Never use `npx` or a language package manager for Playwright or its browser.
- Never disable the sandbox to get a browser to launch.
- Never report a browser run that did not happen.
- Never fake output because the browser cannot launch.

## References

- `preview-screenshots` for interface previews built with a headless browser.
- `repo-conventions` for the Taskfile and the tool pins.
