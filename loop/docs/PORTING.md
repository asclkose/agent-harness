# Porting this harness to your stack

The loop is stack-agnostic; only three things are environment-specific. Nothing below requires
editing the state machine (`bin/harness`) or the loop engine (`hooks/stop_gate.py`) — those are
already generic.

## 0. Install (5 min)
```bash
cp -r agent-loop /path/to/your-project/.harness       # or keep it standalone
cd /path/to/your-project
export HARNESS_HOME=$PWD/.harness
export PATH="$HARNESS_HOME/bin:$PATH"
python3 "$HARNESS_HOME/tests/test_harness.py"          # should print all checks passed
```
Then point Claude Code at the skills/agents/hooks: either run it from `$HARNESS_HOME`, or copy
`.claude/{skills,agents}` into your project's `.claude/` and copy `.claude/settings.json`
(replacing `$CLAUDE_PROJECT_DIR` with the absolute `$HARNESS_HOME` if they differ).

## 1. The three things you must customize

### (a) The guard profile — what "prod" and "sandbox" mean here
Copy a starter and edit: `cp profiles/aws.example.json $HARNESS_HOME/profile.json`.
See `profiles/README.md`. **The one non-obvious rule:** put deploy/stage-shaped signals in
`extra_prod`, but put bare account/bucket/project *names* in `hard_prod` only — a name in
`extra_prod` also blocks **reads** on prod, which breaks the oracle's ability to inspect prod.

Verify with real commands before trusting it:
```bash
probe(){ printf '%s' "{\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"$1\"}}" \
  | python3 "$HARNESS_HOME/hooks/guard_writes.py" >/dev/null 2>&1; echo "exit=$? : $1"; }
probe "<a write to your PROD target>"      # expect 2
probe "<a write to your STAGING target>"   # expect 0
probe "<a READ from your PROD target>"     # expect 0
```

### (b) The build/deploy/test commands — a phase→command map
Write `$HARNESS_HOME/build-map.md` listing, per package/service: the build+test command, the
staging deploy command, and how to run it green. The driver skill reads it at the `draft` /
`sandbox_deploy` / `sandbox_test` phases. Keep it factual — one command per line, no prose.

### (c) The verification oracle — the only part that is really *yours*
`.claude/skills/harness-dq/SKILL.md` holds the archetype check set. Replace its worked example
with **your** falsifiable checks and store the real queries/commands under
`references/queries/`. This is the highest-leverage file in the whole harness: the loop is only
as autonomous as this check set is complete. Pick the oracle that fits your domain (SQL
assertions, a staging endpoint probe, golden-file diff, resource-drift describe).

## 2. Optional: adapt vocabulary
The `ship` phase means "open the PR / merge / publish". `SHIP` in `guard_writes.py` lists
`git push`, `gh pr create|merge`, `glab mr`, `npm/cargo/gem/mvn publish`, `docker push` — trim to
what you actually use. `bin/pre-ship` is the CI-side gate (wire it as a pre-push hook or a CI
step); it refuses unless artifacts are slop-clean, all gates are PASS, and a human approved.

## 3. What NOT to change
- **`bin/harness`** — the state machine. Its guards (can't skip a gate, can't record the wrong
  gate, can't self-approve) are the safety of the whole design.
- **The reviewer's read-only tool list** (`.claude/agents/harness-reviewer.md`: `Read, Grep, Glob`).
  Giving it Edit/Write/Bash lets it "fix and pass" its own review, which destroys the gate.
- **The human gate.** `harness approve` is for a human. If an agent can call it, you have a
  fully autonomous prod-writing loop.

## 4. Sanity checklist before first real run
- [ ] `tests/test_harness.py` passes on your Python (3.7+).
- [ ] Guard probes: prod write blocked, staging write allowed, prod read allowed.
- [ ] `profile.json` in place; `HARNESS_HOME`/PATH exported.
- [ ] `build-map.md` has real commands; `harness-dq` has real checks.
- [ ] Credentials for the run are **read-only against prod** (the guard is a backstop, not the fence).
- [ ] Kill switch known: `harness finish --status blocked` (or delete `runs/ACTIVE`).
