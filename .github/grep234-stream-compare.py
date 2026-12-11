import os
from pathlib import Path
import subprocess
import tempfile
import time

root = Path(os.environ['GITHUB_WORKSPACE'])
name = 'grep.exe' if os.name == 'nt' else 'grep'
bins = [root / d / 'target' / 'release' / name for d in ('original', 'prototype')]
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'input'
    path.write_bytes(b'alpha\r\nvalid\xc3\xa9\r\ninvalid\xff\r\nend\r')
    for args in (['-a', '-n', '-E', 'a.$'], ['-a', '-v', '-x', '-E', 'alpha'],
                 ['-a', '-U', '-n', '-E', 'a.$'], ['-a', '-z', '-E', 'alpha']):
        runs = [subprocess.run([str(binary), *args, str(path)], capture_output=True) for binary in bins]
        assert (runs[0].returncode, runs[0].stdout, runs[0].stderr) == (runs[1].returncode, runs[1].stdout, runs[1].stderr), args
    print('CRLF original/prototype comparisons passed: 4', flush=True)

    # Feed a single long record in short reads, including a split UTF-8 codepoint
    # and an invalid byte. -q keeps output small and pattern absent prevents early exit.
    for bad in (False, True):
        outcomes = []
        for binary in bins:
            proc = subprocess.Popen([str(binary), '-a', '-q', '-E', 'NOT[0-9]PRESENT'],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for i in range(256):
                data = (b'\xa9' + b'x' * 1023 if i == 41 else b'x' * 1023 + (b'\xc3' if i == 40 else b'\xff' if bad and i == 160 else b'x'))
                proc.stdin.write(data)
                proc.stdin.flush()
                time.sleep(0.001)
            proc.stdin.close()
            proc.stdin = None
            out, err = proc.communicate(timeout=30)
            outcomes.append((proc.returncode, out, err))
        assert outcomes[0] == outcomes[1], (bad, outcomes)
    print('Short-read streaming original/prototype comparisons passed: 2', flush=True)
