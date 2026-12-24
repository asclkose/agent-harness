# Guard profiles

A profile points the generic guard at YOUR environment without editing `hooks/guard_writes.py`.
Loaded from `$HARNESS_PROFILE`, else `$HARNESS_HOME/profile.json`. Absent = generic defaults.

| key | meaning |
|---|---|
| `extra_prod` | extra regexes that mark a command as prod → **blocked** |
| `hard_prod` | signals that **veto** the sandbox allowlist (never treat as sandbox) |
| `sandbox_allow` | a write matching one of these (and no `hard_prod`) is **allowed** |
| `mcp_veto` | regexes over an MCP tool's name plus its JSON input; a match is **blocked even after `harness approve`** (a merge, a deploy label) |

Design rule learned the hard way: put **deploy/stage-shaped** signals in `extra_prod`, and put
bare **account/project/bucket names** in `hard_prod` only. If a name goes in `extra_prod`, you also
block *reads* against prod — which breaks the DQ oracle's ability to inspect prod.

Copy one of these to `$HARNESS_HOME/profile.json` and edit, or point `$HARNESS_PROFILE` at a profile
kept with the workspace that owns it. Prod patterns are matched per simple command (`;`, `&&`, `||`,
`|` split the line), so a sandbox token in one part never clears a prod write in another.

Installed workspace-wide, run the guard with `HARNESS_GUARD_SCOPE=active-run` (and the Stop gate
with `HARNESS_STOP_SCOPE=owner`): both then act only on the session recorded as the run's owner.
