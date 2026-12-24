# Final code and conventions verification

As of 2026-11-05. Source: `workflows/implement.json`, `workflows/gated.json`,
`bin/wf`, and `bin/final_verification.py`.

**T2/T3 implementations now have a final check after review fixes, immediately
before PR approval/handoff.** `implement` places `final_verify` before `pr`;
`gated` moves logging before this check and places it before `confirm`, without
replacing the loop engine's human gate.
T0/T1 and `implement-fast` are unchanged. Existing runs keep their frozen phase
lists; they do not silently acquire this gate. Legacy pre-tier states without a
frozen list also skip it. An old run may invoke the helper
manually, but does not get automatic downstream freshness checks.

## What to do

1. Finish implementation, review fixes, evidence/logging and explanation work.
2. Identify the task's diff base (normally its merge base with the target branch).
   Run `wf final-verify --repo /absolute/worktree --base <commit> --describe`.
   Put the returned resolved commit in the manifest's `base` field. Do not use
   the current HEAD as the base if it would hide already committed task changes.
3. Read every required rule source in full. Add task-specific source files not
   discovered automatically. Reconcile the final diff against every applicable
   rule, not just generic best practices. One row per rule: pass with evidence,
   or not applicable with a reason. Unresolved failures block; never label them
   not applicable to get past the gate.
4. Write the manifest outside the source tree and run:

   ```sh
   wf final-verify --repo /absolute/worktree \
     --manifest /scratch/final-manifest.json --output /scratch/final-run-1
   wf pass --evidence /scratch/final-run-1/receipt.json
   ```

   The output directory must be new and outside the worktree. Use check-only
   formatting/lint commands, not autofix commands. Each command runs from the
   worktree root with argv, not implicit shell parsing. Default timeout is 300
   seconds, configurable up to 3600. Failed/timed-out commands retain their logs
   but cannot produce passing evidence. Code/rule changes during execution block
   even if all exit codes were zero. Fix or explicitly ignore generated artifacts
   as appropriate, then rerun; the helper never silently excludes output globs.
5. If later edits make evidence stale, the next `wf pass` refuses and returns the
   run to `final_verify`. Rerun with a new output directory. A changed rule source
   or tampered log/receipt also invalidates evidence. Keep the worktree available
   until the workflow finishes; clean it up afterward. Recheck affected reviewer
   coverage after code fixes; keep the existing two-review-pass limit and ask if
   it is exhausted—this is not a new review loop.

## Manifest example

Replace illustrative commands and evidence with the repo's actual requirements.
The helper requires exactly these five check categories and all four rule
categories. Each required source listed by `--describe` needs at least one rule
row with the indicated category; add more rows to cover its applicable rules.

```json
{
  "base": "<resolved task diff-base commit>",
  "checks": [
    {"category": "syntax", "argv": ["python3", "-m", "compileall", "-q", "src"]},
    {"category": "format", "argv": ["ruff", "format", "--check", "src"]},
    {"category": "lint", "argv": ["ruff", "check", "src"]},
    {"category": "types", "status": "na", "reason": "This repo has no configured static type checker."},
    {"category": "tests", "argv": ["python3", "-m", "pytest", "tests"], "timeout_seconds": 600}
  ],
  "rules": [
    {"category": "repository", "source": "/repo/AGENTS.md", "rule": "Keep imports at module scope", "status": "pass", "evidence": "Reviewed final src/example.py:1-12; no new local imports."},
    {"category": "team", "source": "/vault/team-checklist.md", "rule": "Tests assert returned values", "status": "pass", "evidence": "tests/test_example.py:30 asserts the returned mapping and error response."},
    {"category": "preferences", "source": "/vault/PREFERENCES.md", "rule": "Stay within ticket scope", "status": "pass", "evidence": "Final diff addresses only the described bug; unrelated cleanup is listed separately."},
    {"category": "learnings", "source": null, "rule": "Prior path-specific misses", "status": "na", "reason": "No applicable misses source is configured for this repository."}
  ]
}
```

A configured source that is irrelevant still gets a source-bearing `na` row with
its reason. `null` is only appropriate when no source applies, not a way to omit
one listed by `--describe`. `compileall` may emit ignored bytecode; use the repo's
check command and ensure generated files do not enter its source snapshot.

## What is enforced, and what is not

- The helper actually runs commands and saves exit codes, combined output logs,
  timestamps and their hashes. `wf pass` validates the typed receipt and current
  code/rule hashes; a prose claim such as “all good” is insufficient.
- Source identity is a temporary Git index and content tree, including tracked
  files and nonignored untracked files. The real index is not changed. Git may
  write objects to its object database. Commits/amended messages alone do not
  invalidate unchanged source content. Dirty initialized submodules are
  unsupported; uninitialized submodules retain their recorded Git links.
  The helper does not initialize them or claim to test their dependencies.
  Git operations have a 120-second timeout and fail explicitly; large/filter-heavy
  repos may need a follow-up performance improvement, not silent sampling.
- Receipts bind to this workflow run and absolute worktree; configured isolation
  evidence must agree. Hashes cover the required root/nested/ancestor repository
  rules (both sides of renames), global preferences/ingrained memory (honoring
  `ACTIVITY_GLOBAL` and `ACTIVITY_INGRAIN_TARGET`) and, for configured application repos,
  team rules/checklist/reviewer traps and knowledge/misses sources. Extra manifest
  sources are hashed too. Their contents must be read, not merely included.
- This is **not a hostile-agent sandbox or semantic proof**. The reviewer must
  judge command adequacy, complete applicable-rule coverage, pass evidence and
  `na` reasons. A caller could fabricate local artifacts; the existing independent
  review/audit still matters. Recorded feedback is checked; this does not recover
  every past conversation automatically.
- Ignored untracked build artifacts, external dependencies and external symlink
  targets are outside Git source identity. Keep workflow state outside the source
  tree or ignored. Hashes do not guarantee a reproducible environment. No automatic
  sampling or cap silently drops tracked source paths.
- Failure is not approval. Only an explicitly human-accepted existing
  `wf pass --override "who accepted which exception, and why"` bypasses the gate.
  That is an exception, not a green check. Disclose failed/skipped checks and the
  acceptance in the final report. No new inline “approved” field self-authorizes
  a failed manifest row. As elsewhere in `wf`, the override is auditable text,
  not cryptographic proof of human consent.
- Freshness is checked on later **workflow advances**, not on every arbitrary
  shell command. This does not intercept publishing tools or authorize a push,
  merge, deployment or data deletion. Those retain their separate approval rules.

Tests: `python3 tests/test_final_verification.py`; integrated into the `wf` group
of `tests/run_tests.sh`. Fixtures use temporary repositories, manifests and state.
