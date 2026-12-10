import itertools
import os
import pathlib
import statistics
import subprocess
import tempfile
import time

root = pathlib.Path(os.environ['GITHUB_WORKSPACE'])
bins = {name: root / name for name in ('base-bin', 'head-bin', 'no-validation-bin')}
with tempfile.TemporaryDirectory() as tmp:
    corpus = pathlib.Path(tmp) / 'corpus.txt'
    with corpus.open('w') as f:
        for i in range(80000):
            f.write(f'2024-01-15 10:30:{i % 60:02} {"RAREHIT" if i % 10000 == 0 else "INFO"} worker-{i} request handled in {i % 1000}ms\n')
    assert corpus.read_bytes().count(b'\n') == 80000
    cases = {'scan_regex': ['-q', '-E', 'NON[0-9]EXISTENT_TOKEN'], 'invert': ['-v', 'worker-'], 'fixed': ['-F', 'RAREHIT'], 'search': ['RAREHIT']}
    env = dict(os.environ, LC_ALL='C.UTF-8')
    for name, args in cases.items():
        outcomes = [subprocess.run([str(binary), *args, str(corpus)], capture_output=True, env=env) for binary in bins.values()]
        assert len({(x.returncode, x.stdout, x.stderr) for x in outcomes}) == 1, name
        samples = {key: [] for key in bins}
        orders = list(itertools.permutations(bins))
        for i in range(24):
            for key in orders[i % len(orders)]:
                start = time.perf_counter()
                subprocess.run([str(bins[key]), *args, str(corpus)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, check=False)
                samples[key].append(time.perf_counter() - start)
        med = {key: statistics.median(value) * 1000 for key, value in samples.items()}
        print(f'{name}: ' + ', '.join(f'{key}={v:.3f}ms' for key, v in med.items()), flush=True)
