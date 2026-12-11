import itertools
import os
import pathlib
import random
import statistics
import subprocess
import tempfile
import time

root = pathlib.Path(os.environ['GITHUB_WORKSPACE'])
bins = {name: root / name / 'target/release/grep' for name in ('original', 'prototype')}
rng = random.Random(234)
with tempfile.TemporaryDirectory() as tmp:
    path = pathlib.Path(tmp) / 'input'
    fixtures = [b'good\nz\xffz\nz\xc3\xa9z\ninvalid\xe2', b'good\0z\xffz\0z\xc3\xa9z\0invalid\xe2',
                b'x' * (128 * 1024 - 1) + b'\xc3\xa9\nz\xffz\nend\xe2',
                b'a\n' + b'x' * (128 * 1024 - 5) + b'\xe2\x82\xac\ninvalid\xff',
                b'abc\r\nvalid\xc3\xa9\r\ninvalid\xff\r\n',
                b''.join(rng.choice([b'abc\n', b'z\xffz\n', b'z\xc3\xa9z\n', b'\xe2\n', b'\x00']) for _ in range(5000))]
    cases = [(['-a', '-E', '-n', 'z.z'], 'C.UTF-8'), (['-a', '-E', '-n', 'z.z'], 'C'),
             (['-a', '-v', '-x', '-E', '.*'], 'C.UTF-8'), (['-a', '-o', '-E', 'z.'], 'C.UTF-8'),
             (['-a', '-c', '-w', '-E', 'z.'], 'C.UTF-8'), (['-a', '-z', '-n', '-E', 'z.z'], 'C.UTF-8'),
             (['-a', '-q', '-E', 'not[0-9]present'], 'C.UTF-8')]
    for i, content in enumerate(fixtures):
        path.write_bytes(content)
        for args, locale in cases:
            env = dict(os.environ, LC_ALL=locale)
            runs = [subprocess.run([str(binary), *args, str(path)], capture_output=True, env=env) for binary in bins.values()]
            assert (runs[0].returncode, runs[0].stdout, runs[0].stderr) == (runs[1].returncode, runs[1].stdout, runs[1].stderr), (i, args, locale)
    print(f'Behavior comparisons passed: {len(fixtures) * len(cases)}', flush=True)
    with path.open('w') as f:
        for i in range(80000):
            f.write(f'2024-01-15 10:30:{i % 60:02} {"RAREHIT" if i % 10000 == 0 else "INFO"} worker-{i} request handled in {i % 1000}ms\n')
    cases = {'scan_regex': ['-q', '-E', 'NON[0-9]EXISTENT_TOKEN'], 'invert': ['-v', 'worker-'], 'fixed': ['-F', 'RAREHIT'], 'search': ['RAREHIT'], 'early_exit': ['-q', '-E', 'RARE[H]IT']}
    env = dict(os.environ, LC_ALL='C.UTF-8')
    for name, args in cases.items():
        outcomes = [subprocess.run([str(binary), *args, str(path)], capture_output=True, env=env) for binary in bins.values()]
        assert len({(x.returncode, x.stdout, x.stderr) for x in outcomes}) == 1, name
        samples = {key: [] for key in bins}
        orders = list(itertools.permutations(bins))
        for i in range(24):
            for key in orders[i % len(orders)]:
                start = time.perf_counter()
                subprocess.run([str(bins[key]), *args, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, check=False)
                samples[key].append(time.perf_counter() - start)
        med = {key: statistics.median(value) * 1000 for key, value in samples.items()}
        print(f'{name}: ' + ', '.join(f'{key}={v:.3f}ms' for key, v in med.items()), flush=True)
