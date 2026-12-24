#!/usr/bin/env python3
"""Real Pi PTY gate tests; no model calls, network, global settings, or implementation writes.
Run: python3 tests/pi-gate-e2e.py [case ...]
Requires installed Pi. Uses three isolated child processes at a time.
"""
import base64
import concurrent.futures
import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import tempfile
import time
from pathlib import Path

PROBE = Path(__file__).resolve().with_name('pi-gate-probe.ts')
CASES = ['timeout', 'approve', 'feedback', 'typing', 'wait', 'high', 'enter', 'cancel', 'narrow', 'abort', 'integration', 'integration-cancel', 'typing-a', 'typing-wait', 'controls', 'return', 'medium-width', 'concurrency', 'abort-race', 'pageup', 'wheel', 'click', 'kitty', 'kitty-approve']


def run(case):
    master, slave = pty.openpty()
    width = 35 if case == 'narrow' else 46 if case == 'medium-width' else 120
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 40, width, 0, 0))
    env = dict(os.environ, TERM='xterm-256color', PI_OFFLINE='1', HARNESS_CONTEXT='0')
    temp = tempfile.TemporaryDirectory(prefix='pi-gate-test-')
    env['WF_HOME'] = str(Path(temp.name) / '.wf')
    wf = str(PROBE.parent.parent / 'bin' / 'wf')
    integration = case.startswith('integration')
    def workflow(*arguments, check=True):
        return subprocess.run([wf, *arguments], env=env, capture_output=True, text=True, check=check)
    if integration:
        workflow('start', 'implement-fast', '--tier', 'T0', '--estimate', '1-2m')
        workflow('pass', '--evidence', 'Test fixture: comment-only local change')
        workflow('pass', '--override', 'Test fixture only; no implementation repository')
        assert json.loads(workflow('next', '--json').stdout)['phase'] == 'review_plan'
    race = case in ('concurrency', 'abort-race')
    command = '/gate-race ' + case if race else '/gate-integration' if integration else '/gate-probe ' + (case if case in ('high', 'abort') else 'ordinary')
    args = ['pi', '--tui-mode', 'fullscreen', '--no-extensions', '-e', str(PROBE), '--no-session', '--no-mcp',
            '--no-skills', '--no-prompt-templates', command]
    p = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True)
    os.close(slave)
    raw = bytearray()

    def read_for(seconds, until=None):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if select.select([master], [], [], min(0.1, max(0, end-time.monotonic())))[0]:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                raw.extend(chunk)
            if until and until in raw:
                return True
        return bool(until and until in raw)

    try:
        assert read_for(20, b'GATE_PROBE_RESULT' if race else b'[Ctrl+A] Approve now'), raw.decode(errors='replace')[-5000:]
        shown = time.monotonic()
        if case in ('approve', 'integration'):
            os.write(master, b'\x01')
        elif case == 'kitty-approve':
            os.write(master, b'\x1b[97;5u')
        elif case == 'kitty':
            os.write(master, b'\x1b[97u\r')
        elif case == 'feedback':
            os.write(master, b'\x06Use the smaller scope\r')
        elif case in ('typing', 'typing-a', 'typing-wait'):
            os.write(master, {'typing': b'Please preserve tests', 'typing-a': b'add a regression test first', 'typing-wait': b'wait and change the plan'}[case])
            read_for(15.4)
            assert b'GATE_PROBE_RESULT' not in raw, 'typing did not stop timeout'
            os.write(master, b'\r')
        elif case in ('wait', 'high', 'enter', 'narrow', 'controls', 'return', 'pageup', 'wheel', 'click'):
            if case == 'wait': os.write(master, b'\x17')
            if case == 'enter': os.write(master, b'\r')
            if case == 'controls': os.write(master, b'\t\x1b[5~\x1b[H')
            if case == 'return': os.write(master, b'\x06draft feedback\x17')
            if case == 'pageup': os.write(master, b'\x1b[5~')
            if case == 'wheel': os.write(master, b'\x1b[<64;30;20M')
            if case == 'click': os.write(master, b'\x1b[<0;30;20M\x1b[<0;30;20m')
            read_for(15.4)
            assert b'GATE_PROBE_RESULT' not in raw, f'{case} auto approved'
            os.write(master, b'\x01')
        elif case in ('cancel', 'integration-cancel'):
            os.write(master, b'\x1b')
        assert read_for(20, b'GATE_PROBE_RESULT'), raw.decode(errors='replace')[-5000:]
        # The result may arrive in separate chunks from its marker.
        read_for(0.5)
        match = re.search(rb'GATE_PROBE_RESULT ([A-Za-z0-9+/=]+)', raw)
        assert match, raw.decode(errors='replace')[-3000:]
        result = json.loads(base64.b64decode(match[1]))
        wanted = ('probe_pass' if race else 'timeout_approved' if case in ('timeout', 'medium-width') else 'feedback' if case in ('feedback', 'typing', 'typing-a', 'typing-wait', 'kitty')
                  else 'cancelled' if case in ('cancel', 'abort', 'integration-cancel') else 'approved')
        assert result['decision'] == wanted, result
        if case in ('timeout', 'medium-width'):
            assert b'[Ctrl+W] Wait / return' in raw and b'[Ctrl+F] Feedback' in raw
            assert result['elapsed_ms'] >= 15000 and not result['interacted'], result
            assert time.monotonic() - shown >= 14.9
        if case == 'kitty': assert result['feedback'] == 'a', result
        if case == 'feedback': assert result['feedback'] == 'Use the smaller scope', result
        if case == 'typing': assert result['feedback'] == 'Please preserve tests', result
        if case == 'approve': assert result['elapsed_ms'] < 15000, result
        if integration:
            outcome = workflow('pass', '--evidence', result['receipt_path'], check=False)
            assert outcome.returncode == (4 if case == 'integration-cancel' else 0), outcome.stdout + outcome.stderr
            phase = json.loads(workflow('next', '--json').stdout)['phase']
            assert phase == ('review_plan' if case == 'integration-cancel' else 'build'), phase
        p.wait(timeout=5)
        assert p.returncode == 0, p.returncode
        return f'PASS {case}: {result["decision"]}, {result["elapsed_ms"]:.0f}ms'
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try: p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
        os.close(master)
        temp.cleanup()


if __name__ == '__main__':
    cases = sys.argv[1:] or CASES
    assert all(case in CASES for case in cases), 'Unknown case'
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(run, cases):
            print(result, flush=True)
