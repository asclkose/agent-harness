# Review before implementation

As of 2026-11-04. Source: the user's requested countdown gate and explicit decisions to cover all harness implementations and require approval for high-risk plans.

**Every new `implement`, `implement-fast`, and `gated` run stops at `review_plan` before local implementation.** In Pi, the `implementation_gate` tool displays a compact overview and a prominent 15-second countdown. Other clients require an explicit user response; a shell sleep is not an interactive gate.

## What the user sees

```text
──────────────────────────────────────────────────────────
  AUTO-BEGIN IN 00:15
  [███████████████]  Risk: ORDINARY
[Ctrl+A] Approve now  [Ctrl+F] Feedback
[Ctrl+W] Wait / return  [Esc] Cancel
Typing pauses for feedback · ↑/↓ scroll
──────────────────────────────────────────────────────────
PLAN: <one-sentence outcome>
1. <change>
2. <verification>
TOP RISKS:
• <risk and its mitigation>
ESTIMATE: <range>
Local implementation only. Separate approvals still apply.
```

Keep the entire plan, steps, risks, and estimate under 100 words, with one to three steps and risks. This is a quick overview, not a substitute for a detailed specification or formal plan approval when required.

- **No interaction:** an ordinary plan auto-approves after the full 15 seconds from initial rendering.
- **Ctrl+A:** explicitly approve from the review panel. Ordinary letters and Enter never approve, so typing “actually…” or “wait…” cannot accidentally start implementation.
- **Ctrl+F, or start typing:** the countdown stops and an input field opens. Enter sends feedback; the agent must revise the plan and request a fresh review. Ctrl+W returns to the paused overview and keeps the feedback draft. Inside feedback, Ctrl+A is an editing key, not approval.
- **Ctrl+W, Enter, arrows, or any other interaction:** stop auto-start. Wait is indefinite, not an unannounced extension of the timer. Use Ctrl+A from the overview when ready.
- **Escape / Ctrl+C:** cancel. The agent must stop and await a new request, not immediately reopen the gate.
- **High risk:** no auto-start timer; explicit approval is always required.
- **Small terminal:** if the complete overview cannot fit, auto-start is disabled. Scroll with arrows or enlarge the terminal; approval remains explicit.
- **Fullscreen scrolling/mouse/focus changes:** also stop auto-start, including events Pi consumes before the panel sees them. The gate observes stdin without consuming it and removes its observer on every exit. Known terminal-query replies are ignored; unknown or mixed terminal traffic conservatively pauses rather than risking an unseen approval.

If your terminal or multiplexer intercepts Ctrl+A/Ctrl+W, use its send-key/passthrough command (for example GNU screen's default Ctrl+A then `a` sends a literal Ctrl+A). Ordinary typing still pauses safely; no hidden timer resumes while you resolve the binding. This UI does not change terminal keybindings.

The risk label is visible. The agent must classify permissions/auth, data loss, public API/CLI changes, infrastructure, T3, or uncertain cases as high risk. Pi also forces T3 to high risk. Other risk classification remains the agent's judgment, not an automatic security analysis.

## Workflow contract

1. Research and write a plan before making implementation changes. Do not launch background writers yet.
2. Reach `review_plan` with `wf next`.
3. Call `implementation_gate` **alone**. Do not batch it with writes, shell changes, or agents. Pi can execute sibling tools concurrently.
4. Await the result. Only `approved` or `timeout_approved` authorizes the stated local implementation. Feedback needs a revised plan and a new gate. Cancel/abort does not authorize anything.
5. Pass `review_plan` with the receipt path returned by the tool. The `plan-review` validator checks the run identity, workflow/state path, risk, decision, presentation and decision timestamps, and elapsed time. A high-risk or interacted timeout cannot pass.
6. Continue to build (or gated's handoff). A changed scope needs a fresh review, not reuse of the old plan's consent.

An approved review does **not** authorize pushing, publishing, deleting user data, production changes, or bypassing an existing formal plan approval. Their separate approval requirements remain binding. Bypass-permissions mode does not make this UI disappear.

### Other clients / unavailable UI

Show the same short plan, top risks, risk label and estimate, then ask the user to approve, give feedback, or wait. **Silence is not approval outside the working Pi countdown UI.** After explicit approval, save a manual receipt as described in `wf next`; include the exact user approval quote. `wf pass` validates it as manual evidence, not a Pi-generated timeout. Manual receipts are agent-recorded evidence, not independently authenticated user events.

Print, JSON, RPC, non-TTY sessions, rendering failures, shutdown and aborted tool calls cannot silently auto-approve. Reload cancels an open panel; it does not resurrect its timer. Repeating a review requires a fresh interaction.

## Loading and scope

`pi/harness-context.ts` registers this tool from `pi/implementation-gate.ts`. Existing harness shims load it on the next Pi launch or `/reload`; no installer run, global package edit, or new home-directory link is required. `HARNESS_CONTEXT=0` disables the context pack, not the review tool.

The workflow step is added to new runs. An already-running workflow that has passed the insertion point is not retroactively rewound; show an explicit review if implementation has not begun. The implementation of this gate itself was explicitly approved by the user before code changes.

This is a **workflow gate, not a sandbox against a hostile agent**. It blocks new tool calls while its UI is open, but cannot undo tools that already started or stop arbitrary shell commands outside the workflow. Receipts are local evidence, not cryptographically authenticated authorization. Existing explicit `wf --override` behavior remains auditable and requires a real human-accepted reason; it is not a silence-based fallback.

## Verification

```sh
node --test tests/test-implementation-gate.mjs
python3 tests/test_plan_review.py
python3 tests/pi-gate-e2e.py
bash tests/run_tests.sh wf
```

The state-machine tests use a fake clock for the exact 15-second/input boundary and resolve-once behavior. The PTY tests run the installed Pi and the actual panel, assert the decisions (not only screen text), exercise timeout, early approval, feedback, typing, hold, high risk, Enter, cancellation, narrow rendering, fullscreen PageUp/mouse events and Kitty-encoded typing, and forbid network requests. Deterministic race probes explicitly assert that a concurrent second gate is rejected before a second workflow read, and that aborting after UI approval rejects the tool without creating an approval receipt. The workflow tests reject stale, malformed, wrong-run, cancelled and unsafe timeout receipts. Pi must be installed to run the PTY tests; other tests do not require a paid model request.
