import os, pathlib, statistics, subprocess, tempfile, time
root = pathlib.Path(os.environ['GITHUB_WORKSPACE'])
base, head = root / 'base/target/release/grep', root / 'head/target/release/grep'
with tempfile.TemporaryDirectory() as tmp:
    corpus = pathlib.Path(tmp) / 'corpus.txt'
    with corpus.open('w') as f:
        for i in range(80000):
            f.write(f'2024-01-15 10:30:{i % 60:02} {"RAREHIT" if i % 10000 == 0 else "INFO"} worker-{i} request handled in {i % 1000}ms\n')
    assert corpus.read_bytes().count(b'\n') == 80000
    cases = {'scan_literal': ['-q', 'NONEXISTENT_TOKEN_XYZ'], 'scan_regex': ['-q', '-E', 'NON[0-9]EXISTENT_TOKEN'], 'search': ['RAREHIT'], 'fixed': ['-F', 'RAREHIT'], 'invert': ['-v', 'worker-'], 'icase': ['-Ei', 'rarehit']}
    env = dict(os.environ, LC_ALL='C.UTF-8')
    for name, args in cases.items():
        outcomes = [subprocess.run([str(bin), *args, str(corpus)], capture_output=True, env=env) for bin in (base, head)]
        if (outcomes[0].returncode, outcomes[0].stdout, outcomes[0].stderr) != (outcomes[1].returncode, outcomes[1].stdout, outcomes[1].stderr):
            raise SystemExit(f'{name}: output or status differs')
        samples = {str(base): [], str(head): []}
        for n in range(24):
            for bin in ((base, head) if n % 2 == 0 else (head, base)):
                start = time.perf_counter()
                subprocess.run([str(bin), *args, str(corpus)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env, check=False)
                samples[str(bin)].append(time.perf_counter() - start)
        b = statistics.median(samples[str(base)])
        h = statistics.median(samples[str(head)])
        print(f'{name}: base {b*1000:.3f}ms head {h*1000:.3f}ms change {(h/b-1)*100:.1f}%', flush=True)
