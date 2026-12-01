#!/usr/bin/env python3
"""Run memcheck.py against every sample and assert the exit code and the state.

No tenant, no token, no network. Each case asserts BOTH numbers that a caller
would act on: the exit code a pipeline gates on, and the state label a human
reads. An exit code that is right for the wrong reason is still a bug.

    python tests/run_tests.py
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "memcheck.py"
SAMPLES = ROOT / "samples"

# sample, expected exit, expected state, expected false-control kinds
CASES = [
    ("store-operations.md", 0, "OK", []),
    ("scattered.md", 0, "OK", []),
    ("no-guidance.md", 2, "ABSENT", []),
    ("generic.md", 3, "GENERIC", []),
    ("false-control.md", 4, "FALSE_CONTROL", ["retention", "visibility"]),
]

# Extra assertions that pin down behaviour the exit code alone would not catch.
EXTRA = {
    "store-operations.md": lambda d: d["under_memory_heading"] is True,
    "scattered.md": lambda d: d["under_memory_heading"] is False,
}


def run(sample: str) -> tuple[int, dict]:
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), str(SAMPLES / sample), "--json"],
        capture_output=True,
        text=True,
    )
    if not proc.stdout.strip():
        raise SystemExit(f"no output for {sample}: {proc.stderr}")
    return proc.returncode, json.loads(proc.stdout)


def main() -> int:
    failures = 0
    for sample, want_exit, want_state, want_kinds in CASES:
        code, data = run(sample)
        kinds = [f["kind"] for f in data["false_control"]]
        problems = []
        if code != want_exit:
            problems.append(f"exit {code}, wanted {want_exit}")
        if data["state"] != want_state:
            problems.append(f"state {data['state']}, wanted {want_state}")
        if sorted(kinds) != sorted(want_kinds):
            problems.append(f"false_control {kinds}, wanted {want_kinds}")
        extra = EXTRA.get(sample)
        if extra and not extra(data):
            problems.append("extra assertion failed")

        if problems:
            failures += 1
            print(f"FAIL  {sample}: " + "; ".join(problems))
        else:
            detail = f"exit {code}, {data['state']}"
            if kinds:
                detail += f", {'+'.join(kinds)}"
            print(f"ok    {sample}: {detail}")

    print()
    print(f"{len(CASES) - failures}/{len(CASES)} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
