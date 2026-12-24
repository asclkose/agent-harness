#!/usr/bin/env python3
"""
Deterministic anti-slop linter (a small, honest version of the pattern the NAS
package ships as scripts/lint-slop.py).

  lint_slop.py --check <paths...>   exit 1 if any finding (default mode)
  lint_slop.py --fix   <paths...>   rewrite mechanical tells in place

It does NOT judge whether prose is *true* — that's the grounding gate's job.
It only catches mechanical "AI slop" tells so they never reach a PR or a doc.
"""
from __future__ import annotations
import argparse
import re
import sys
from pathlib import Path

BANNED = [
    "seamless", "seamlessly", "robust", "delve", "unlock", "empower", "leverage",
    "in today's fast-paced", "game-changer", "game changer", "cutting-edge",
    "best-in-class", "elevate", "supercharge", "effortless", "revolutionary",
    "at the end of the day", "it's worth noting that", "in conclusion,",
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000026FF\U00002700-\U000027BF\U0001F000-\U0001F0FF\U0001F1E6-\U0001F1FF]")
GLYPHS = {"✅": "Yes", "❌": "No", "✔": "Yes", "✖": "No", "✨": ""}
SCAN_EXT = {".md", ".py", ".json", ".txt", ".sh", ".sql", ".yaml", ".yml"}

def scan_text(t: str):
    findings = []
    for i, line in enumerate(t.splitlines(), 1):
        low = line.lower()
        for w in BANNED:
            if w in low:
                findings.append((i, f"banned marketing phrase: '{w}'"))
        if EMOJI.search(line):
            findings.append((i, "decorative emoji"))
        for g in GLYPHS:
            if g in line:
                findings.append((i, f"bare status glyph {g!r} (use a word)"))
    return findings

def fix_text(t: str) -> str:
    for g, rep in GLYPHS.items():
        t = t.replace(g, rep)
    return EMOJI.sub("", t)

def iter_files(paths):
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for f in p.rglob("*"):
                if f.is_file() and f.suffix in SCAN_EXT:
                    yield f
        elif p.is_file():
            yield p

def main() -> int:
    ap = argparse.ArgumentParser(description="anti-slop linter")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--fix", action="store_true", help="rewrite mechanical tells in place")
    a = ap.parse_args()
    total = 0
    for f in iter_files(a.paths):
        try:
            t = f.read_text()
        except Exception:
            continue
        findings = scan_text(t)
        if a.fix:
            nt = fix_text(t)
            if nt != t:
                f.write_text(nt)
                print(f"fixed: {f}")
            continue
        for (ln, msg) in findings:
            print(f"{f}:{ln}: {msg}")
            total += 1
    if total and not a.fix:
        print(f"\n{total} slop finding(s). Clean them (or run --fix for mechanical ones).",
              file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
