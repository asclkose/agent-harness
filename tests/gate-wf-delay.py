#!/usr/bin/env python3
"""Test-only wf wrapper, copied under a temporary directory by pi-gate-probe.ts.
Produces real wf next output, with deterministic barriers before its first/second reads.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parent.parent
mode = (root / 'mode').read_text()
reads = len(list(root.glob('read-*'))) + 1
(root / f'read-{reads}').touch()
barrier = 'releaseInitial' if mode == 'concurrency' and reads == 1 else 'releasePost' if mode == 'abort-race' and reads == 2 else None
if barrier:
    deadline = time.monotonic() + 8
    while not (root / barrier).exists():
        if time.monotonic() >= deadline:
            raise SystemExit('test barrier timed out')
        time.sleep(0.01)
env = dict(os.environ, WF_HOME=str(root / 'fixture'))
raise SystemExit(subprocess.call([os.environ['GATE_REAL_WF'], 'next', '--json'], env=env))
