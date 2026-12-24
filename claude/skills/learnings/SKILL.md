---
name: learnings
description: Capture and resurface knowledge gaps. Use when I say I do not know/have not used/am unfamiliar with something, when explaining an unfamiliar technology, or when asked what I should learn or to quiz me.
---

# Learnings

A knowledge-gap ledger. Two jobs: **record** gaps when they surface, and **resurface** them when
the topic comes back or there is idle time.

Store: `$LEARNINGS_DIR` (default `~/notes/learnings`), one file per topic,
`<kebab-topic>.md`, plus `INDEX.md` as a one-line-per-topic table of contents.

## Recording

Trigger on any of: "I don't know X", "I've never used X", "I'm not familiar with X", "what is X",
or you notice the user accepting an explanation of X without pushback in an area they otherwise
know well.

**Record the gap, not a tutorial.** A generic X explainer is worthless — the docs already exist.
Capture what was situational: why X came up *here*, what specifically was confusing, and what the
resolution was.

```markdown
---
topic: <name>
first_seen: <YYYY-MM-DD>
last_seen: <YYYY-MM-DD>
encounters: <n>
confidence: none | shaky | working | solid
---

## Why it came up
<the concrete situation, with the repo/file if relevant>

## What was confusing
<the specific misconception or gap — this is the valuable part>

## Resolution
<what actually clarified it, with a link or file:line>

## Open questions
- <still unclear>

## Related
[[other-topic]]
```

On a repeat encounter: bump `encounters`, update `last_seen`, append to "Why it came up", and
raise `confidence` only if the user demonstrated understanding — never just because it was
explained again.

## Resurfacing

- **On recurrence:** when a recorded topic comes up again, say so before explaining, and start
  from the recorded misconception rather than from scratch: "This is the third time <topic> has
  come up — last time the confusing part was <X>. Has that clicked?"
- **On request** ("what should I learn", "quiz me"): rank by `encounters` desc, then `confidence`
  asc. Recurring gaps at low confidence are the highest-value ones.
- **Quizzing:** ask about the *recorded misconception*, one question at a time, and do not reveal
  the answer until they have tried. Update `confidence` from how they actually answer.

## Rules

- **Never inflate confidence.** An unearned `solid` silently removes the topic from resurfacing,
  which is the whole value of the ledger.
- **Do not record what the repo already documents** — that is a pointer, not a gap. Link it.
- Keep the index one line per topic; the detail lives in the topic file.
- If an existing file covers the topic, update it. Never create a near-duplicate.
