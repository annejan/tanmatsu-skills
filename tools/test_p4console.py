#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Anne Jan Brouwer
# SPDX-License-Identifier: MIT
"""Test p4console.py on a pty: plain, --until, --grep, the exit codes.

    python3 tools/test_p4console.py

Touches no badge.
"""
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
W = tempfile.mkdtemp(prefix="p4console-test-")
shutil.copy(os.path.join(HERE, "..", "skills", "tanmatsu", "scripts", "p4console.py"), W)
PY = sys.executable


def case(name, args, lines, want_out, want_code):
    m, s = pty.openpty()
    open(W + '/p4port.sh', 'w').write('#!/bin/sh\necho %s\n' % os.ttyname(s)); os.chmod(W + '/p4port.sh', 0o755)
    def feed():
        time.sleep(0.5)
        for l in lines:
            os.write(m, l.encode() + b'\r\n'); time.sleep(0.1)
    threading.Thread(target=feed, daemon=True).start()
    r = subprocess.run([PY, W + '/p4console.py'] + args, capture_output=True, text=True)
    out = r.stdout.replace('\r', '')
    ok = out == want_out and r.returncode == want_code
    print('ok  ' if ok else 'FAIL', name, '' if ok else repr((out, r.returncode, r.stderr)))
    os.close(m); os.close(s)
    return ok
L = ['boot', 'dbp: cycles 1000', 'noise', 'dbp: cycles 1200', 'Leaving: done', 'launcher boot']
r = [
 case('plain', ['--seconds', '2'], L, '\n'.join(L) + '\n', 0),
 case('until', ['--seconds', '5', '--until', 'Leaving: done'], L, '\n'.join(L[:5]) + '\n', 0),
 case('until+grep', ['--seconds', '5', '--until', 'Leaving: done', '--grep', 'cycles'], L, 'dbp: cycles 1000\ndbp: cycles 1200\nLeaving: done\n', 0),
 case('grep only', ['--seconds', '2', '--grep', '^dbp'], L, 'dbp: cycles 1000\ndbp: cycles 1200\n', 0),
 case('until not seen', ['--seconds', '2', '--until', 'never'], L, '\n'.join(L) + '\n', 4),
 case('bad regex', ['--seconds', '1', '--until', '('], L, '', 1),
]
print(f"{sum(r)}/{len(r)} passed")
sys.exit(0 if all(r) else 1)
