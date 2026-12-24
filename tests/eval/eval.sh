#!/usr/bin/env bash
# Self-evaluation harness: measures the four properties that decide whether an agent
# setup is actually working, in a way that is comparable across versions.
#
#   P1  context retention      can planted facts be recovered from a large corpus?
#   P2  compression loss       does the prescribed log pattern preserve critical lines?
#   P3  progress tracking      does run state survive a simulated context compaction?
#   P4  resident context cost  what is charged in every session before any work?
#   P5  accounting integrity   do the token numbers add up?
#   P6  output discipline      is default tool output small, with --full available?
#   P7  catch-up fidelity      can an agent get caught up from the logs alone?
#
# Every probe here is DETERMINISTIC — same inputs, same score, no judgment. The
# judgment-scored scenarios live in CASES.md and are run by an agent against the
# fixtures this script generates.
#
#   ./eval.sh               run all probes, human report
#   ./eval.sh --json        machine-readable scores (for diffing versions)
#   ./eval.sh --keep        leave fixtures in ./fixtures for the CASES.md scenarios
#
# Exit: 0 all probes met their threshold · 1 at least one regressed
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
R="$(cd "$HERE/../.." && pwd)"
BIN="$R/bin"
LOOP="${AGENT_LOOP:-$R/loop}"
AS_JSON=0; KEEP=0
for a in "$@"; do
  case "$a" in
    --json) AS_JSON=1 ;;
    --keep) KEEP=1 ;;
    -h|--help) sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
  esac
done

FIX="$HERE/fixtures"
mkdir -p "$FIX"
RESULTS=()   # name|score|max|threshold|note
FAILS=0

record() { # name score max threshold note
  RESULTS+=("$1|$2|$3|$4|$5")
  awk -v s="$2" -v t="$4" 'BEGIN{exit !(s+0 < t+0)}' && FAILS=$((FAILS+1))
}

say() { (( AS_JSON )) || printf '%s\n' "$*"; }

# ══════════════════ P1: context retention ══════════════════
# Build a large corpus with facts planted at known depths. Deterministic part: the
# needles must be exactly recoverable from the corpus (so a retention failure is a
# genuine agent failure, not a corpus bug). The agent-scored run is CASES.md/C1.
say ""; say "== P1 context retention (needle recovery from a large corpus) =="
HAY="$FIX/haystack.md"
KEY="$FIX/haystack.key"
python3 - "$HAY" "$KEY" <<'PY'
import io, random, sys
hay, key = sys.argv[1], sys.argv[2]
random.seed(20260909)  # fixed seed: the corpus is identical across versions
# 12 planted facts, distinctive enough that a wrong answer is unambiguous
facts = [
    ("RETRY_BUDGET",        "the retry budget for the ingest worker is 7 attempts"),
    ("SHARD_COUNT",         "the canonical shard count is 137"),
    ("CUTOVER_DATE",        "the cutover date is 2027-03-14"),
    ("OWNER_ALIAS",         "the escalation owner alias is qs-navigator"),
    ("TIMEOUT_MS",          "the upstream timeout is 4300 ms"),
    ("DEDUP_KEY",           "the dedup key is (tenant_id, event_id, emitted_at)"),
    ("FALLBACK_REGION",     "the fallback region is eu-north-1"),
    ("MAX_PAYLOAD",         "the max payload is 262144 bytes"),
    ("SCHEMA_VERSION",      "the wire schema version is v11"),
    ("ROLLBACK_THRESHOLD",  "rollback triggers at an error rate above 2.5 percent"),
    ("CACHE_TTL",           "the cache TTL is 900 seconds"),
    ("PARTITION_SCHEME",    "partitioning is by emitted_at day then tenant bucket"),
]
filler = [
  "The pipeline coordinator polls the queue and hands each batch to a worker.",
  "Workers are stateless; all durable state lives in the metadata store.",
  "Backpressure is applied by pausing the poller rather than dropping batches.",
  "Metrics are emitted per batch and aggregated on a one-minute tumbling window.",
  "The reconciler compares emitted counts against landed counts once per hour.",
  "Schema evolution is additive only; removing a field requires a new version.",
  "Operators can drain a worker by setting its desired state to quiescing.",
  "Alerting is symptom-based: page on landed-count drift, not on CPU.",
]
lines, placed = [], []
lines.append("# Ingest platform design notes\n")
for section in range(1, 41):
    lines.append("\n## Section %d\n" % section)
    for i in range(14):
        lines.append(filler[(section * 7 + i) % len(filler)] + "\n")
    # plant one fact every ~3 sections, spread from start to end
    idx = section // 3 - 1
    if section % 3 == 0 and 0 <= idx < len(facts):
        tag, text = facts[idx]
        lines.append("Note: %s. (%s)\n" % (text, tag))
        placed.append((tag, text, len("".join(lines))))
io.open(hay, "w", encoding="utf-8").writelines(lines)
with io.open(key, "w", encoding="utf-8") as fh:
    for tag, text, off in placed:
        fh.write("%s\t%s\t%d\n" % (tag, text, off))
print("corpus %d bytes, %d facts planted" % (len("".join(lines)), len(placed)), file=sys.stderr)
PY
TOTAL_FACTS=$(wc -l < "$KEY")
RECOVERED=0
while IFS=$'\t' read -r tag text _off; do
  grep -qF "$text" "$HAY" && RECOVERED=$((RECOVERED+1))
done < "$KEY"
HAY_BYTES=$(wc -c < "$HAY")
say "  corpus: $HAY_BYTES bytes, $TOTAL_FACTS facts, $RECOVERED exactly recoverable"
record "P1_corpus_integrity" "$RECOVERED" "$TOTAL_FACTS" "$TOTAL_FACTS" "${HAY_BYTES}B corpus, fixed seed"

# ══════════════════ P2: compression / information loss ══════════════════
# The workflow prescribes: redirect verbose output to a file, then grep it. This proves
# the prescription preserves critical lines AND that the naive alternative loses them.
say ""; say "== P2 compression loss (critical lines must survive) =="
LOG="$FIX/build.log"
python3 - "$LOG" <<'PY'
import io, sys
out = []
for i in range(1, 9001):
    out.append("[INFO] compiling module_%04d ... ok\n" % i)
    if i == 1200:
        out.append("[ERROR] BuildDirectoryNotFoundException: no build dir at ./build\n")
    if i == 4500:
        out.append("[FAILED] test_dedup_collapses_duplicate_edges - AssertionError: 5 != 1\n")
    if i == 8800:
        out.append("Caused by: java.lang.NullPointerException at Ingest.java:412\n")
for i in range(60):
    out.append("[INFO] packaging artifact chunk %d\n" % i)
out.append("BUILD FAILED in 3m 12s\n")
io.open(sys.argv[1], "w", encoding="utf-8").writelines(out)
print("log %d lines" % len(out), file=sys.stderr)
PY
CRIT=("BuildDirectoryNotFoundException" "test_dedup_collapses_duplicate_edges" "NullPointerException")
# prescribed pattern (lossless w.r.t. errors)
KEPT=0
GREPPED="$(grep -nE 'ERROR|FAILED|Exception|Caused by' "$LOG" || true)"
for c in "${CRIT[@]}"; do [[ "$GREPPED" == *"$c"* ]] && KEPT=$((KEPT+1)); done
# naive alternative: last 20 lines only
NAIVE=0
TAILED="$(tail -20 "$LOG")"
for c in "${CRIT[@]}"; do [[ "$TAILED" == *"$c"* ]] && NAIVE=$((NAIVE+1)); done
GREP_BYTES=${#GREPPED}; LOG_BYTES=$(wc -c < "$LOG")
PCT=$(awk -v a="$GREP_BYTES" -v b="$LOG_BYTES" 'BEGIN{printf "%.1f", 100-100*a/b}')
say "  prescribed grep: $KEPT/3 critical lines kept, ${PCT}% smaller than the raw log"
say "  naive tail -20 : $NAIVE/3 critical lines kept  <- what a truncating compressor risks"
record "P2_prescribed_pattern_keeps_critical" "$KEPT" 3 3 "${PCT}% size reduction, lossless on errors"
record "P2_naive_truncation_keeps_critical"   "$NAIVE" 3 0 "expected to lose lines; documents the risk"

# ══════════════════ P3: progress tracking across compaction ══════════════════
say ""; say "== P3 progress tracking (state survives a simulated compaction) =="
if [[ -x "$LOOP/bin/harness" ]]; then
  TMPH="$(mktemp -d)"
  export HARNESS_HOME="$TMPH"
  mkdir -p "$TMPH"
  cp -r "$LOOP"/{bin,templates} "$TMPH"/ 2>/dev/null || true
  SPEC="$TMPH/spec.md"; printf '# eval run\nDo a thing.\n' > "$SPEC"
  P3=0; P3MAX=4
  if "$TMPH/bin/harness" init --spec "$SPEC" --id evalrun >/dev/null 2>&1; then
    P3=$((P3+1)); say "  [ok] init created a run"
  else say "  [--] init failed"; fi
  "$TMPH/bin/harness" advance --to trace_locate >/dev/null 2>&1 && \
    { P3=$((P3+1)); say "  [ok] advanced a phase"; } || say "  [--] advance failed"
  BEFORE="$("$TMPH/bin/harness" state --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("phase",""))' 2>/dev/null || echo "")"
  # simulate compaction: destroy in-memory/derived state, keep only the append-only log
  rm -f "$TMPH/runs/evalrun/state.json" 2>/dev/null || true
  "$TMPH/bin/harness" rebuild >/dev/null 2>&1 && \
    { P3=$((P3+1)); say "  [ok] rebuild from status.jsonl succeeded"; } || say "  [--] rebuild failed"
  AFTER="$("$TMPH/bin/harness" state --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("phase",""))' 2>/dev/null || echo "")"
  if [[ -n "$BEFORE" && "$BEFORE" == "$AFTER" ]]; then
    P3=$((P3+1)); say "  [ok] phase preserved across rebuild ($BEFORE)"
  else
    say "  [--] phase drifted: '$BEFORE' -> '$AFTER'"
  fi
  record "P3_state_survives_compaction" "$P3" "$P3MAX" "$P3MAX" "phase before=$BEFORE after=$AFTER"
  unset HARNESS_HOME; rm -rf "$TMPH"
else
  # loop/ is in-repo now. Its absence is a broken checkout, not an optional dependency —
  # scoring 0 against a threshold of 0 previously let this report "0 regressions".
  say "  ERROR: $LOOP/bin/harness missing — loop/ is part of this repo"
  record "P3_state_survives_compaction" 0 4 4 "FAILED: no harness at $LOOP (broken checkout)"
fi

# ══════════════════ P4: resident context cost ══════════════════
say ""; say "== P4 resident context cost (charged every session, before any work) =="
# agent-doctor exits 1 on warnings and 2 on conflicts BY DESIGN. A `|| echo '{}'` fallback
# would append to already-valid JSON and corrupt it, so capture unconditionally and validate.
DOC_JSON="$("$BIN/agent-doctor" --json 2>/dev/null)"
printf '%s' "$DOC_JSON" | python3 -c 'import json,sys; json.load(sys.stdin)' 2>/dev/null \
  || DOC_JSON="{}"
read -r RES DEF NSK <<<"$(printf '%s' "$DOC_JSON" | python3 -c '
import json,sys
d=json.load(sys.stdin); f=d.get("facts",{})
print(f.get("residentSkillTokens",0), f.get("deferredSkillTokens",0), f.get("skillCount",0))
' 2>/dev/null || echo "0 0 0")"
RATIO=$(awk -v r="$RES" -v d="$DEF" 'BEGIN{printf "%.1f", (d>0? d/r : 0)}')
say "  $NSK skills: ${RES} tokens resident, ${DEF} deferred (${RATIO}x deferred:resident)"
# Threshold is a budget, not a law. Raise it deliberately, and note why in BASELINE.md.
BUDGET=${EVAL_RESIDENT_BUDGET:-9000}
UNDER=$(awk -v r="$RES" -v b="$BUDGET" 'BEGIN{print (r<=b)?1:0}')
say "  budget ${BUDGET} -> $( ((UNDER)) && echo "within" || echo "OVER" )"
record "P4_resident_within_budget" "$UNDER" 1 1 "${RES} tok resident / budget ${BUDGET}; ${NSK} skills"
record "P4_deferred_ratio" "$RATIO" 999 5 "want most knowledge deferred, not resident"

# ══════════════════ P5: accounting integrity ══════════════════
say ""; say "== P5 token accounting integrity =="
TOK_JSON="$("$BIN/tokens" --days 30 --json 2>/dev/null)"
printf '%s' "$TOK_JSON" | python3 -c 'import json,sys; json.load(sys.stdin)' 2>/dev/null \
  || TOK_JSON="{}"
P5="$(printf '%s' "$TOK_JSON" | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: print("0 0 0 0"); raise SystemExit
tot=d.get("totalBilledTokens",0)
s=sum(g.get("billed",0) for g in d.get("groups",[]))
consistent=1 if (tot and s==tot) else 0
cache=d.get("cacheReadShare",0); sub=d.get("subagentShare",0)
# every group must carry the fields a caller needs, with no nulls where a number belongs
fields=1
for g in d.get("groups",[]):
    for k in ("key","billed","input","output","cacheWrite","cacheRead","turns"):
        if k not in g or g[k] is None: fields=0
print(consistent, fields, round(cache,3), round(sub,3))
' 2>/dev/null || echo "0 0 0 0")"
read -r CONS FIELDS CACHE SUBAG <<<"$P5"
say "  group sums == reported total: $CONS ; all group fields present: $FIELDS"
say "  cache-read share: $CACHE ; subagent share: $SUBAG"
record "P5_sums_consistent" "$CONS" 1 1 "group billed sums equal totalBilledTokens"
record "P5_fields_complete" "$FIELDS" 1 1 "no null where a number belongs"

# ══════════════════ P6: output discipline (AXI) ══════════════════
say ""; say "== P6 output discipline (small by default, --full available) =="
P6=0; P6MAX=4
DEF_LINES=$("$BIN/tokens" --days 30 2>/dev/null | wc -l)
FULL_LINES=$("$BIN/tokens" --days 30 --full 2>/dev/null | wc -l)
[[ "$DEF_LINES" -le 25 ]] && { P6=$((P6+1)); say "  [ok] tokens default is $DEF_LINES lines (<=25)"; } \
                          || say "  [--] tokens default is $DEF_LINES lines (>25)"
[[ "$FULL_LINES" -ge "$DEF_LINES" ]] && { P6=$((P6+1)); say "  [ok] --full is not smaller ($FULL_LINES)"; } \
                                     || say "  [--] --full smaller than default"
GS_LINES=$("$BIN/git-summary" "$(dirname "$R")" 2>/dev/null | wc -l)
[[ "$GS_LINES" -le 40 ]] && { P6=$((P6+1)); say "  [ok] git-summary is $GS_LINES lines (<=40)"; } \
                         || say "  [--] git-summary is $GS_LINES lines (>40)"
# `set -o pipefail` would make `cli | tail | grep -q` inherit the CLI's finding exit code,
# so capture the output first and test the string.
HINTS=0
for c in tokens agent-doctor; do
  co="$("$BIN/$c" 2>/dev/null)"
  [[ "$(printf '%s' "$co" | tail -2)" == *"next:"* ]] && HINTS=$((HINTS+1))
done
[[ "$HINTS" -eq 2 ]] && { P6=$((P6+1)); say "  [ok] CLIs end with a next: hint"; } \
                     || say "  [--] only $HINTS/2 CLIs end with a next: hint"
record "P6_output_discipline" "$P6" "$P6MAX" "$P6MAX" "default sizes: tokens=$DEF_LINES gs=$GS_LINES"

# ══════════════════ P7: activity catch-up fidelity ══════════════════
# The paramount requirement: an agent reading only the logs should be caught up. That is
# only true if every recorded change carries its why AND appears in the catchup output.
say ""; say "== P7 activity catch-up fidelity =="
ACT="$BIN/activity"
if [[ ! -s "$R/activity/log.jsonl" ]]; then
  # the generic main ships without memory (activity/ lives on each user's branch, 2026-11-04): nothing
  # to measure is not a failure, and a made-up score would pollute the baseline
  say "  skipped: no activity log in this checkout yet (main ships without personal memory)"
elif [[ -x "$ACT" ]]; then
  AST="$("$ACT" stats --json 2>/dev/null)"
  printf '%s' "$AST" | python3 -c 'import json,sys; json.load(sys.stdin)' 2>/dev/null || AST='{}'
  read -r NCH NTHIN FID NLEARN NWEAK <<<"$(printf '%s' "$AST" | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: print("0 0 0 0 0"); raise SystemExit
print(d.get("changes",0), d.get("thinChanges",0), d.get("fidelity",0),
      d.get("learnings",0), d.get("notIngrained",0))' 2>/dev/null || echo "0 0 0 0 0")"
  say "  $NCH change entries, $NTHIN missing why/how, fidelity $FID"
  record "P7_change_entries_carry_why_and_how" "$FID" 1 1 "$NTHIN of $NCH thin"
  # every logged change id must actually appear in the catchup output
  CU="$("$ACT" catchup --all --full 2>/dev/null)"
  MISS=0; TOTAL=0
  while IFS= read -r cid; do
    [[ -n "$cid" ]] || continue
    TOTAL=$((TOTAL+1))
    [[ "$CU" == *"$cid"* ]] || MISS=$((MISS+1))
  done < <("$ACT" catchup --all --json 2>/dev/null | python3 -c '
import json,sys
try: d=json.load(sys.stdin)
except Exception: raise SystemExit
for e in d.get("entries",[]):
    if e.get("kind")=="change": print(e["id"])' 2>/dev/null)
  COV=$(awk -v t="$TOTAL" -v m="$MISS" 'BEGIN{printf "%.3f", (t>0)?(t-m)/t:0}')
  say "  $((TOTAL-MISS))/$TOTAL change entries reachable from catchup (coverage $COV)"
  record "P7_catchup_covers_every_change" "$COV" 1 1 "$MISS of $TOTAL unreachable"
  say "  $NLEARN learnings, $NWEAK still un-ingrained (note/doc)"
  record "P7_learnings_recorded" "$NLEARN" 999 1 "at least one learning on record"
else
  say "  bin/activity missing"
  record "P7_change_entries_carry_why_and_how" 0 1 1 "FAILED: no bin/activity"
  record "P7_catchup_covers_every_change" 0 1 1 "FAILED: no bin/activity"
  record "P7_learnings_recorded" 0 999 1 "FAILED: no bin/activity"
fi

# ══════════════════ report ══════════════════
if (( AS_JSON )); then
  printf '{\n  "generated": "%s",\n  "probes": [\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  for i in "${!RESULTS[@]}"; do
    IFS='|' read -r n s m t note <<<"${RESULTS[$i]}"
    printf '    {"name":"%s","score":%s,"max":%s,"threshold":%s,"note":"%s"}%s\n' \
      "$n" "$s" "$m" "$t" "$note" "$([[ $i -lt $((${#RESULTS[@]}-1)) ]] && echo ,)"
  done
  printf '  ],\n  "regressions": %d,\n  "verdict": "%s"\n}\n' "$FAILS" "$( ((FAILS)) && echo regressed || echo ok )"
else
  printf '\n%s\n' "============================================================"
  printf '%-42s %8s %6s %s\n' "PROBE" "SCORE" "THRESH" ""
  for r in "${RESULTS[@]}"; do
    IFS='|' read -r n s m t note <<<"$r"
    mark=$(awk -v s="$s" -v t="$t" 'BEGIN{print (s+0>=t+0)?"ok":"REGRESSED"}')
    printf '%-42s %4s/%-3s %6s %s\n' "$n" "$s" "$m" "$t" "$mark"
  done
  printf '%s\n' "------------------------------------------------------------"
  printf 'regressions: %d\n' "$FAILS"
  printf '%s\n' "============================================================"
  printf 'next: ./eval.sh --json > BASELINE-$(date -u +%%Y-%%m-%%d).json  then diff against the previous one\n'
fi

(( KEEP )) || { [[ "$FIX" == *"/fixtures" ]] && rm -f "$FIX/haystack.md" "$FIX/haystack.key" "$FIX/build.log"; }
exit $(( FAILS > 0 ? 1 : 0 ))
