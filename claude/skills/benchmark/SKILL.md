---
name: benchmark
description: A/B compare two tools, models, prompts, or configs on the same task and report tokens, wall-clock, cost, and correctness. Use when asked which is faster/cheaper/better, to benchmark or compare options, or to justify adopting a tool.
---

# Benchmark

Turn "this feels faster" into a number. Most agent-tooling claims are self-reported on the
author's workload; the only number that matters is yours.

## Method

1. **Define the task set.** 5+ tasks minimum, from *your* real work, not toy prompts. One task
   is an anecdote. Write them down before running anything.
2. **Define the correctness oracle first.** Before measuring speed, decide how you will know an
   answer is right — a test that passes, an exact expected string, a diff against a known-good
   output. **A benchmark without a correctness check measures how fast you can be wrong.**
3. **Fix everything except the variable.** Same task text, same repo state (`git stash` or a
   fresh `wt` per run), same model unless the model *is* the variable.
4. **Run 3+ times per condition.** Agent runs vary a lot. Report median and range, not one number.
5. **Measure from the transcript, not by feel.** `tokens --days 1 --by session --json` after each
   run. Wall-clock from the shell.
6. **Report the losses too.** If a condition won 4 of 6 and lost 2, show all 6. A table with no
   red rows is a table you should not trust.

## Report format

```
# <A> vs <B> — <n> tasks x <k> runs

Variable: <the one thing that differed>
Oracle:   <how correctness was decided>
Held fixed: model, repo state, task text, machine

| Task | Cond | Correct | Billed tok (med) | Wall (med) | Est $ |
|---|---|---|---|---|---|
| 1 add-endpoint | A | 3/3 | 412k | 1m48s | 0.62 |
| 1 add-endpoint | B | 2/3 | 180k | 1m12s | 0.27 |

## Verdict
<B> cut tokens 56% but failed 1/3 on <task>. <recommendation, with the condition attached>

## Caveats
- <n> tasks is small; <what would change the conclusion>
- <anything you could not hold fixed>
```

## Rules

- **Never report a percentage without the absolute numbers behind it.** "60% fewer tokens" from
  100 to 40 is noise.
- **Distinguish billed tokens from cost.** Cache reads are usually the bulk of billed tokens and
  are much cheaper than fresh input. A tool that cuts cache reads saves fewer dollars than the
  token count suggests. Check `tokens` output: cache-read share is reported.
- **Distinguish input from output savings.** A skill that makes the model answer more briefly
  saves output tokens while *adding* input tokens every turn to carry its own instructions. Net
  can be negative on already-terse work.
- **State when a result is irreproducible** rather than dropping it.
- Adopt on the strength of your own numbers, never on a star count.
