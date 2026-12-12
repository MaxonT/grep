import hashlib
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

root = Path(os.environ['GITHUB_WORKSPACE'])
bins = {'base': root / 'base/target/release/grep', 'head': root / 'prototype/target/release/grep'}
with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    log = directory / 'app.log'
    with log.open('w') as output:
        for i in range(800_000):
            if i % 10_000 == 0:
                text = f'2024-01-15 10:30:{i % 60:02} RAREHIT worker-{i} special marker seen\n'
            elif i % 100 == 0:
                text = f'2024-01-15 10:30:{i % 60:02} ERROR worker-{i} connection reset\n'
            else:
                text = f'2024-01-15 10:30:{i % 60:02} INFO  worker-{i} request handled in {i % 1000}ms\n'
            output.write(text)
    (directory / 'data.bin').write_bytes(b'\x00\x01\x02\x03RAREHIT in binary blob' + bytes(4096))
    assert log.read_bytes().count(bytes([10])) == 800_000
    assert (directory / 'data.bin').read_bytes().startswith(bytes([0, 1, 2, 3]))
    scenarios = {
        'recursive_no_binary': ['-rI', 'RAREHIT', str(directory)],
        'regex_no_match': ['-q', '-E', 'NON[0-9]EXISTENT_TOKEN', str(log)],
        'context': ['-C', '3', 'RAREHIT', str(log)],
        'only_matching': ['-o', 'RAREHIT', str(log)],
        'filename_lineno_color': ['-Hn', '--color=always', 'RAREHIT', str(log)],
    }
    for scenario, args in scenarios.items():
        signatures = []
        for binary in bins.values():
            result = subprocess.run([str(binary), *args], capture_output=True, check=False, timeout=30)
            signatures.append((result.returncode, hashlib.sha256(result.stdout).hexdigest(), result.stderr))
        if signatures[0] != signatures[1]:
            raise RuntimeError(f'{scenario}: base and head results differ: {signatures}')
        samples = {'base': [], 'head': []}
        for i in range(16):
            for name in (('base', 'head') if i % 2 == 0 else ('head', 'base')):
                start = time.perf_counter()
                result = subprocess.run([str(bins[name]), *args], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
                elapsed = time.perf_counter() - start
                if result.returncode != signatures[0][0] or result.stderr:
                    raise RuntimeError(f'{scenario} {name}: unexpected exit {result.returncode} {result.stderr!r}')
                if i:
                    samples[name].append(elapsed)
        base = statistics.median(samples['base'])
        head = statistics.median(samples['head'])
        print(f'{scenario}: base {base * 1000:.2f} ms, head {head * 1000:.2f} ms, change {(head / base - 1) * 100:+.1f}%, 15 interleaved runs; output and exit status matched', flush=True)
