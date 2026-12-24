#!/usr/bin/env bash
# UserPromptSubmit hook (supplementary). Re-injects the grounding directive each
# turn so it survives context compaction. The load-bearing enforcement is the
# always-on CLAUDE.md/context steering + the Stop-hook + lint-slop + pre-ship gate;
# this is a cheap reinforcement. Remove it if you find it noisy.
cat <<'EOF'
[harness grounding] Ground every material claim in a primary source (code / docs / live infrastructure / database) and cite it inline, or mark it UNVERIFIED. Observe the artifact (run the query, read the file, re-fetch the run) rather than trusting a summary. No uncited absolutes ("always", "never", "guaranteed"). A verifier never grades its own work.
EOF
