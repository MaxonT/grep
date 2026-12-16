"""Diagnostic process timings on a controlled ASCII corpus, not a correctness fix."""
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time

bins = {name: Path('/tmp') / ('grep-' + name) for name in ('base', 'merge', 'no-validation')}
with tempfile.TemporaryDirectory(prefix='grep-perf-') as temp:
    directory = Path(temp)
    corpus = directory / 'app.log'
    with corpus.open('w') as out:
        for i in range(800_000):
            payload = 'RAREHIT special marker' if i % 10000 == 0 else f'worker-{i} request handled'
            out.write(f'2024-01-15 10:30:{i % 60:02} {payload}\n')
    (directory / 'data.bin').write_bytes(b'\0\1\2\3RAREHIT' + bytes(4096))
    cases = {
        'recursive': ['-rI', 'RAREHIT', str(directory)],
        'regex_no_match': ['-q', '-E', 'NON[0-9]EXISTENT_TOKEN', str(corpus)],
        'context': ['-C', '3', 'RAREHIT', str(corpus)],
        'only_matching': ['-o', 'RAREHIT', str(corpus)],
        'extended_icase': ['-Ei', 'rarehit', str(corpus)],
    }
    result = {'purpose': 'controlled experiment; bypassing UTF-8 validation is unsafe for arbitrary input',
              'corpus_bytes': corpus.stat().st_size, 'pairs': 12, 'cases': {}}
    for name, args in cases.items():
        env = dict(os.environ, LC_ALL='C.UTF-8')
        fingerprints = {}
        for label, binary in bins.items():
            proc = subprocess.run([str(binary), *args], env=env, capture_output=True, timeout=30)
            fingerprints[label] = [proc.returncode, hashlib.sha256(proc.stdout).hexdigest(), hashlib.sha256(proc.stderr).hexdigest()]
        if len({tuple(x) for x in fingerprints.values()}) != 1:
            raise RuntimeError(f'output mismatch: {name}: {fingerprints}')
        samples = {label: {'cpu_ms': [], 'wall_ms': []} for label in bins}
        for pair in range(12):
            order = list(bins)
            if pair % 2:
                order.reverse()
            for label in order:
                before = resource.getrusage(resource.RUSAGE_CHILDREN)
                start = time.perf_counter_ns()
                proc = subprocess.run([str(bins[label]), *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
                wall = (time.perf_counter_ns() - start) / 1e6
                after = resource.getrusage(resource.RUSAGE_CHILDREN)
                cpu = 1000 * ((after.ru_utime + after.ru_stime) - (before.ru_utime + before.ru_stime))
                if proc.returncode != fingerprints[label][0]:
                    raise RuntimeError(f'unexpected exit: {name} {label} {proc.returncode}')
                samples[label]['cpu_ms'].append(cpu)
                samples[label]['wall_ms'].append(wall)
        medians = {label: {kind: statistics.median(values) for kind, values in measures.items()} for label, measures in samples.items()}
        paired = {label: statistics.median(100 * (a / b - 1) for a, b in zip(samples[label]['cpu_ms'], samples['merge']['cpu_ms'])) for label in ('base', 'no-validation')}
        result['cases'][name] = {'fingerprints': fingerprints, 'samples': samples, 'medians': medians, 'paired_cpu_percent_vs_merge': paired}
        print(name, json.dumps({'medians_ms': medians, 'paired_cpu_percent_vs_merge': paired}), flush=True)
    print('RESULT_JSON ' + json.dumps(result), flush=True)
