# Anti-slop / evidence-first architecture

A pipeline for producing claims that are grounded by construction, not by hope. Follow it
whenever you write `result.md`, `review.md`, a root-cause, or an answer that gates a
decision.

## The 8 steps
1. **Classify** the question / task and its blast radius.
2. **Retrieve** the primary evidence (code, queries, run output, docs).
3. **Sufficiency gate** — is the evidence enough to answer? If not, go get more or mark the
   gap UNVERIFIED. Do not proceed on vibes.
4. **Draft from evidence only** — write only what the retrieved evidence supports.
5. **Extract atomic claims** — break the draft into individual factual claims.
6. **Label each claim**: `ENTAILED` (evidence supports it), `CONTRADICTED`, `UNSUPPORTED`
   (no evidence), or `NOT_VERIFIABLE` (can't be checked here).
7. **Release gate** — a deterministic style/slop check (`lib/lint_slop.py`) plus: no
   CONTRADICTED claims, no load-bearing UNSUPPORTED claims. The deterministic gate **cannot
   confirm truth** — it only blocks obvious slop and unlabeled absolutes; step 6 is where
   truth is judged.
8. **State status** — ship with the labels attached (or an explicit UNVERIFIED note).

## Why
The mechanical linter and the human/reviewer gate catch *form*; this pipeline catches
*substance*. Together they're why the loop chases fewer wrong assumptions across a long run.
