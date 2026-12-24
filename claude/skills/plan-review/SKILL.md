---
name: plan-review
description: Render a plan, design, or set of options as a reviewable artifact with per-element comment pins instead of a wall of markdown. Use when presenting a plan, design, tradeoffs, or a comparison for feedback, or when asked to write up a plan for review.
---

# Plan review

Planning is one of the two places human attention actually pays off, and a wall of terminal
markdown is the worst surface for it — the best feedback you can give is "that part is wrong".
Render it so every decision is individually addressable.

## Pick the renderer

**Default to `lavish` when node is available.** It closes the feedback loop: `lavish-axi poll`
long-polls and delivers the user's annotations straight back to you, with no copy-paste round
trip. It also annotates *selected text* (not just whole blocks), auto-detects layout problems,
matches the target project's design system, and has an `input` playbook for collecting structured
decisions from inside the artifact.

Use `plan-render` instead when any of these hold:
- node is unavailable, or the box has no outbound network (`lavish` fetches via `npx -y` per call)
- you want one committable, self-contained file with no server and no runtime dependency
- the content is sensitive enough that you do not want a `share` subcommand within reach

They are not redundant: `lavish` is a general HTML artifact review surface with a live loop;
`plan-render` is a zero-dependency markdown-to-annotatable-HTML converter. `lavish` is more
capable; `plan-render` has a smaller blast radius.

### With `lavish`

Follow the skill's own instruction: **read the live CLI guidance first**, because installed copies
of its docs go stale.

```bash
npx -y lavish-axi playbook            # list playbooks; open EVERY one that matches
npx -y lavish-axi playbook plan       # + comparison / diagram / input as applicable
npx -y lavish-axi design              # design-direction priority + CDN snippet
npx -y lavish-axi .lavish/plan.html   # open the review session
npx -y lavish-axi poll .lavish/plan.html   # foreground; do NOT background or kill it
```

Rules that matter:
- Keep `poll` in the **foreground**. Never `nohup`/`&`/`disown` it just to keep it alive.
- Do not chase a layout issue the user has not queued.
- **`share` publishes PUBLICLY to a third-party host (ht-ml.app) by default.** Never run it on
  anything sensitive; use `--private` and hand the user the generated password, or don't share.
- State which of the three design sources you used and why.

### Viewing the artifact on a headless host

`lavish-axi` serves on `127.0.0.1` on the machine it runs on. On a remote/headless dev host there
is no browser there, so **always print the tunnel command with the URL**:

```bash
# on the LAPTOP, not the dev host:
ssh -N -L 4387:127.0.0.1:4387 <dev-host>
# then open the http://127.0.0.1:4387/session/... URL in the laptop browser
```

The port is whatever `lavish-axi` reported. This keeps the live `poll` loop working and nothing
leaves the host. Fallbacks if a tunnel is not possible: `lavish-axi export <file> --out <path>`
gives a portable single file to copy off the box (loses the live loop), and
`lavish-axi share --private` publishes to a third-party host behind a password (content leaves
the machine — never for sensitive work).

### With `plan-render`

```bash
plan-render PLAN.md          # -> PLAN.html, self-contained, no server, no network
```
Tell the user the path. They annotate, click **Copy feedback for agent**, and paste it back.
Comments live in `localStorage` keyed by the file's absolute path — re-rendering to the same path
keeps them; moving the file orphans them.

## Write the plan to be reviewable

`plan-render` gives a comment pin to `##`/`###` headings, unchecked `- [ ]` items, and these block
markers. `lavish` benefits from the same structure even though it can pin anything.

```markdown
## Section title

> DECISION: Token lifetime — 15 minutes with refresh, or 1 hour without?
> Shorter is safer but adds a refresh path.

> OPTION A: 15m access + 7d refresh. Industry default, more moving parts.

> OPTION B: 1h access, no refresh. Simpler, wider blast radius if leaked.

> RISK: Rotating the signing key invalidates every live token at once.

> ASSUMPTION: The mobile client can store a refresh token securely.

- [ ] Do we need server-side revocation on logout?
```

## Content rules

- **Lead with the decisions, not the narrative.** A plan is a set of choices; prose is context for
  them. No `DECISION` blocks means you have not surfaced the real choices.
- **Every DECISION gets at least two real OPTIONs**, each with its tradeoff. "Option B: do it
  badly" is not an option.
- **Recommend a default for each decision and say why.** A plan that asks the user to decide
  everything has offloaded the work rather than done it.
- **State assumptions explicitly.** Unstated assumptions are where plans fail, and they are cheap
  to correct at this stage.
- **Mark unknowns as `- [ ]`** rather than guessing. A guessed requirement that reaches code costs
  far more than a question.
- **Do not pad with implementation detail** you will get right anyway. Reviewer attention is the
  scarce resource; spend it on what is only reversible now.

## After feedback

Address every numbered comment, and say explicitly what you changed and what you rejected and
why — silently dropping a comment is worse than arguing with it. Re-render, repeat until there are
no open decisions. **Then start building**, without asking for further input: the whole point is
that requirements are pinned down.
