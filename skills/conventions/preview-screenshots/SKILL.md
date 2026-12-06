---
name: preview-screenshots
description: "House convention for interface previews of an app on a website: rendered from the real app with invented fixture data by one repeatable task, small fixed size images, labelled as previews. Use when adding, changing or reviewing screenshots of an app on a landing page."
---

# Preview screenshots

One way to build interface previews, so every website shows them the same honest way.

## When to use

- A landing page or website shows screenshots of an app.
- Existing previews are regenerated, extended or reviewed.
- The sandbox blocks the browser while previews are built.

## Rules

### When a preview is allowed

- Only a view that exists in the app today.
- Only a view that shows real content, never one with only placeholder text.
- Only invented fixture data: fictitious names, reserved test domains, made up amounts.
- Never real customer data, never a real name or address.
- A product in development must not look finished. Every image says it is a preview.

### Build

- One documented task builds all previews, for example `task landing:previews`.
- The task builds the app, serves it from a local static server and starts no real backend.
- The script answers every API request from fixtures. A request without a fixture fails the run.
- The script fixes the clock and the time zone and turns animations off.
- A headless browser renders each view, once per language and once per colour mode.
- Languages are German and English. Modes are light and dark, or one readable variant.
- The images are committed. A new view needs its fixtures and its page texts in every language.
- The list of views lives in one place. The page and the script both read it.

### Pins

- The browser automation library comes from `mise`, pinned in `mise.toml`. Never `npx`.
- The headless browser is fetched in a Taskfile step with the pinned library's CLI.
- The encoder is `sharp`, a dev dependency. It is an image library, not a tool.
- The browser writes PNG or JPEG. `sharp` converts to WebP or AVIF with fixed settings.

### Output

- WebP or AVIF, never PNG on the page.
- One fixed size for all images, for example 1200 by 750 pixels.
- `width` and `height` are set on every image element.
- A size budget per image is stated in a constant, for example 80 KiB.
- The script fails above the budget. A test checks the committed files against it.
- The page picks the light or dark image by the chosen colour mode, else by the system.

### Reproducible files

- Two runs of the task give the same files. The rule is firm.
- The repository checks it: run the task twice and compare the hashes of the outputs.
- The same app build, browser build and operating system give the same bytes.
- Fonts may differ across operating systems. Regenerate on one machine only.
- First result: two runs gave identical files. `git status --short` showed no change and the
  sizes matched byte for byte.
- Limit: one machine without the sandbox, no CI confirmation.
- Still open: a CI run or a second machine would confirm it. Report that result back to this skill.

### Label

- Each image carries a visible label, `Vorschau` or `Preview`, in the markup and not in the pixels.
- The label is the label component of the shared web library. Never a private copy.
- Each alt text says preview, in the page language.
- A test fails when an alt text lacks the word.

### Sandbox

- Verified once: the browser download works in the sandbox.
- Verified once: launching the browser fails under the macOS sandbox, then crashes with a trap signal.
- Verified once: `mise` could not install the npm package for the library in the sandbox, a TLS error.
- Generate the images on a machine without the sandbox. The user or CI runs the task.
- The agent still builds the script, the fixtures, the page and the tests.
- The agent reports the restriction, the failing command and who can run the task.
- The agent never fakes images: no mock up, no hand drawn picture, no stock screenshot.
- The agent never commits placeholder files under the real names.

## Steps

1. Read `website-conventions` and find the shared web library and its label component.
2. List the views that exist. Write fixtures with invented data only.
3. Pin the browser automation library in `mise.toml`. Add the browser fetch to the Taskfile.
4. Write the script: static server, fixture answers, fixed clock, animations off, render, encode.
5. Add the budget check to the script and a test over the committed files.
6. Add the label and alt texts in every language. Add the test for the alt word.
7. Add the twice and compare check for the outputs.
8. Run the task where a browser can launch. If that fails, report it and stop at that point.
9. Run the repository's verify command, see `repo-conventions` Config `verify`.

## Guardrails

- Never show a view that does not exist.
- Never use real customer data or real names in a fixture.
- Never let an unmatched API request pass or hit a live backend.
- Never ship an image without the label and an alt text that says preview.
- Never fake an image because the browser cannot launch.
- Never install the library or the browser with `npx` or a language package manager.
- Never claim the same files across runs without the check that proves it.

## References

- `playwright` for the setup of the browser automation library, when the repository uses it.
- `website-conventions` for the shared web library and the page rules.
- `repo-conventions` for the Taskfile and the verify command.
