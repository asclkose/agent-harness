---
name: harness-sandbox
description: Deploy the drafted change to the staging/sandbox stage and run it green — before any ship. Never touches prod. Use at the sandbox_deploy / sandbox_test phases of a harness run.
---

# harness-sandbox — sandbox deploy + green run

Sandbox-test happens **before** the ship step, never after. prod stays read-only.

Environments come from the workspace build map (`wf config` → `loop.build_map`), which says
which ones need approval. Prefer the cheapest environment that exercises the change for real
(local probes and tests, then a devbox or minikube, then a preview stack). **An environment that
needs code pushed off the machine needs the human's approval first.** If that is the only real
check, do not push: write what you need approved in `result.md`, advance to `review`, and record
`FAIL:escalate` there (`harness record` only works at a gate), which stops the loop for the human.

## sandbox_deploy
1. Confirm the target is the staging/sandbox stage (a non-prod account/profile). If you can't
   confirm it's non-prod, **stop and treat it as prod** — do not deploy.
2. Deploy to that stage (e.g. the pipeline sandbox / beta stage, alpha internal-deploy stage). The
   PreToolUse guard blocks prod/irreversible commands; if it blocks you, you targeted prod.
3. On a clean deploy → `harness advance --to sandbox_test`.

## sandbox_test
1. Trigger the job / run the tests in sandbox until green.
2. Capture the **evidence** to `evidence/`: run id, terminal state (e.g. SUCCESS), key
   counters (rows in/out, `memoryBytesSpilled`, partitions), and the output location.
   These are exactly what the reviewer and the DQ oracle will re-check.
3. Write a one-paragraph "what ran and where" into `result.md` with the run id cited.
4. Green + evidence saved → `harness advance --to review`.

## On failure
Run the self-heal protocol (`context/self-heal-protocol.md`): detect the anomaly, 5-Whys to
a grounded root cause, fix in the next `draft`, redeploy, re-run. Cite the failing run id.
Do not mark anything green without an observed successful run.
