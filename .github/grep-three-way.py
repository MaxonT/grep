import hashlib
import os
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

root = Path(os.environ["GITHUB_WORKSPACE"])
bins = {name: root / directory / "target/release/grep" for name, directory in
        (("base", "base"), ("pr", "pr"), ("prototype", "prototype"))}
with tempfile.TemporaryDirectory() as temp:
    directory = Path(temp)
    log = directory / "app.log"
    with log.open("w") as output:
        for i in range(800_000):
            level = "RAREHIT" if i % 10_000 == 0 else "ERROR" if i % 100 == 0 else "INFO"
            output.write(f"2024-01-15 10:30:{i % 60:02} {level} worker-{i} request in {i % 1000}ms\n")
    (directory / "data.bin").write_bytes(b"\x00\x01\x02\x03RAREHIT in binary blob" + bytes(4096))
    assert log.read_bytes().count(b"\n") == 800_000
    scenarios = {
        "recursive_no_binary": ["-rI", "RAREHIT", str(directory)],
        "regex_no_match": ["-q", "-E", "NON[0-9]EXISTENT_TOKEN", str(log)],
        "context": ["-C", "3", "RAREHIT", str(log)],
        "only_matching": ["-o", "RAREHIT", str(log)],
        "filename_lineno_color": ["-Hn", "--color=always", "RAREHIT", str(log)],
    }
    for scenario, args in scenarios.items():
        signatures = []
        for binary in bins.values():
            result = subprocess.run([str(binary), *args], capture_output=True, check=False, timeout=30)
            signatures.append((result.returncode, hashlib.sha256(result.stdout).digest(), result.stderr))
        if not all(signature == signatures[0] for signature in signatures):
            raise RuntimeError(f"{scenario}: differing output or exit status")
        samples = {name: [] for name in bins}
        names = list(bins)
        for iteration in range(19):
            order = names[iteration % 3:] + names[:iteration % 3]
            if iteration % 2:
                order.reverse()
            for name in order:
                start = time.perf_counter()
                result = subprocess.run([str(bins[name]), *args], stdout=subprocess.DEVNULL,
                                        stderr=subprocess.PIPE, timeout=30)
                elapsed = time.perf_counter() - start
                if result.returncode != signatures[0][0] or result.stderr:
                    raise RuntimeError(f"{scenario}: unexpected exit from {name}")
                if iteration:
                    samples[name].append(elapsed)
        medians = {name: statistics.median(values) for name, values in samples.items()}
        print(f"{scenario}: base {medians['base']*1000:.2f} ms; "
              f"PR {medians['pr']*1000:.2f} ms ({(medians['pr']/medians['base']-1)*100:+.1f}%); "
              f"prototype {medians['prototype']*1000:.2f} ms ({(medians['prototype']/medians['base']-1)*100:+.1f}%); "
              "18 interleaved runs, matching output and status", flush=True)
