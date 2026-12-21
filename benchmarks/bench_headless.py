"""Measure the server's own overhead, excluding Blender itself.

Blender's startup and render time dominate every real call and depend
on the machine and scene, so this benchmark deliberately measures what
this code controls, using a fake executable that exits immediately:

* how fast invalid input (syntax error, bad timeout) is rejected
  without spawning a process,
* the spawn/report round trip on top of an instant process,
* how a megabyte of script output is capped,
* how closely a timeout fires to the requested limit.

Run: ``python benchmarks/bench_headless.py`` (writes JSON to stdout,
or to ``--output PATH``). Numbers in the README come from this script.
"""

import argparse
import json
import os
import platform
import stat
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from blender_mcp.headless import MAX_OUTPUT_CHARS, run_headless


def percentile(values, fraction):
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(fraction * len(ordered)))
    return ordered[index]


def timed(fn, repeats):
    durations = []
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        durations.append((time.perf_counter() - start) * 1000)
    return {
        "repeats": repeats,
        "median_ms": round(statistics.median(durations), 3),
        "p95_ms": round(percentile(durations, 0.95), 3),
    }


_counter = 0


def fake_executable(directory, body):
    global _counter
    _counter += 1
    path = Path(directory) / f"blender-{_counter}"
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if os.name != "posix":
        sys.exit("This benchmark uses a POSIX shell fake; run it on Linux or macOS.")

    with tempfile.TemporaryDirectory() as directory:
        instant = fake_executable(directory, "echo done\nexit 0\n")
        loud = fake_executable(
            directory, "python3 -c \"print('x' * 1000000)\"\n"
        )
        hanging = fake_executable(directory, "sleep 30\n")

        syntax = timed(
            lambda: run_headless("def broken(:", timeout=5, executable=instant), 200
        )
        round_trip = timed(
            lambda: run_headless("print('hi')", timeout=10, executable=instant), 50
        )

        loud_result = run_headless("print('hi')", timeout=30, executable=loud)
        loud_timing = timed(
            lambda: run_headless("print('hi')", timeout=30, executable=loud), 10
        )

        timeout_runs = []
        for _ in range(5):
            start = time.perf_counter()
            result = run_headless("print('hi')", timeout=0.3, executable=hanging)
            timeout_runs.append(time.perf_counter() - start)
            assert result.timed_out

    report = {
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "note": "Fake instant executable: server overhead only, Blender startup excluded.",
        "syntax_error_rejection": syntax,
        "spawn_report_round_trip": round_trip,
        "one_megabyte_output": {
            **loud_timing,
            "returned_chars": len(loud_result.output),
            "cap_chars": MAX_OUTPUT_CHARS,
            "truncated": loud_result.output_truncated,
        },
        "timeout_accuracy": {
            "requested_seconds": 0.3,
            "median_actual_seconds": round(statistics.median(timeout_runs), 3),
            "repeats": len(timeout_runs),
        },
    }
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
