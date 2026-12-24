# Safety invariants

These hold for every run, at every phase. They are enforced by mechanism, not by memory.

1. **Propose-first.** The agent drafts and stages; it never auto-ships. Shipping requires a
   human.
2. **Human gate.** No ship, merge, or prod-facing action happens until all gates are PASS and
   a human runs `harness approve`. Enforced by `hooks/guard_writes.py` (blocks ship/push
   pre-approval) and `bin/pre-ship`.
3. **prod is read-only.** All writes land in the sandbox/staging environment first. If you cannot
   confirm a target is non-prod, treat it as prod and stop. Enforced by `guard_writes.py`
   (blocks prod profiles/contexts, mutating cloud/infra verbs, delete-*/terminate-*). A human may
   set `HARNESS_ALLOW_PROD=1` for a single command as a deliberate override.
4. **No destructive commands.** `rm -rf /`, `mkfs`, `dd`, fork bombs, `chmod -R 777 /`, force
   pushes — blocked unconditionally.
5. **Least privilege.** Prefer ReadOnly credentials; scope tools to what the phase needs;
   never `tools: ["*"]` for a subagent. The reviewer has read-only tools by construction.
6. **Budget + no-spin.** Every run has a `max_iterations` cap and per-gate `max_attempts`;
   the Stop hook allows the turn to end on no-progress rather than looping forever.
7. **Andon cord.** To halt a run: `harness finish --status blocked` (or delete
   `runs/ACTIVE`). The Stop hook then stops nudging continuation.

## Governance note
A harness run typically touches credentials + infrastructure (pipelines, object storage, IAM,
databases, keys). If your org has a security/architecture review or policy-lookup process for
those decisions, consult it **before** wiring credentials or a deploy role, and record the
outcome in the run's `plan.md`. If that process is unavailable, apply least-privilege by
default and flag the run for a real review. The prod signals in `guard_writes.py` are generic
examples — point the guard at your environment with a **profile** (`profiles/*.json`,
`extra_prod`/`hard_prod`/`sandbox_allow`) rather than editing the file. See `docs/PORTING.md`.

## Residual risks the command guard cannot catch (least-privilege is the real control)
`guard_writes.py` blocks prod **writes by verb** (cp/sync/put/update/create/delete/…) and by
name/identity signals, but a Bash-string denylist is defense-in-depth, not the primary rail.
It cannot reliably see:
- a **prod bucket/table whose name contains no "prod"** — indistinguishable from sandbox by
  string alone (this is why we block writes broadly and clear sandbox writes with
  `HARNESS_ALLOW_PROD=1`, ideally paired with a sandbox-target allowlist);
- **ambient/default credentials** pointing at prod (instance profile, SSO default, exported
  keys);
- **obfuscated / indirected execution** — `eval`, `base64 -d | bash`, `boto3` in
  `python -c`, `s5cmd`/`rclone`/presigned `curl -X PUT`.
The guard's mutation-verb list is **curated, not exhaustive**: any AWS write verb not
enumerated in `guard_writes.py` is residual risk (treat the denylist as defense-in-depth,
not a complete allow/deny). Currently covered families include s3 cp/mv/rm/sync;
put/delete/update/create/modify/write/upload/copy/restore/purge/replace/import; send/publish/
submit/add/invoke; authorize/revoke/register/deregister/associate/disassociate/enable/disable/
reboot/stop/reset/cancel; and the compute/ETL lifecycle triggers.

The durable control for all of the above is **read-only prod credentials for the run role**;
the guard is the backstop, not the fence.
