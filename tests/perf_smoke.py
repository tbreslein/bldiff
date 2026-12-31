#!/usr/bin/env python3
"""Practical local performance smoke benchmark for bldiff.

Build first (`blood build -o bldiff`), then run:
  python3 tests/perf_smoke.py [--bldiff PATH] [--files N] [--lines N]

Measures launch-to-first-paint, auto-reload latency after a worktree edit,
and Space collapse/expand round-trip in a real tmux terminal. Pure-function
microbenchmarks live in bench_tests.blood and run with `blood bench`.
"""

from __future__ import annotations

import argparse
import os
import shutil
import statistics
import subprocess
import tempfile
import time
from pathlib import Path


def tmux(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["tmux", *args], text=True, capture_output=True)


def capture(session: str) -> str:
    return tmux("capture-pane", "-p", "-t", session).stdout


def wait_for(session: str, needle: str, timeout: float) -> float:
    start = time.monotonic()
    deadline = start + timeout
    last = ""
    while time.monotonic() < deadline:
        last = capture(session)
        if needle in last:
            return time.monotonic() - start
        time.sleep(0.02)
    raise AssertionError(f"timed out waiting for {needle!r}; screen:\n{last}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bldiff", default=str(Path(__file__).resolve().parent.parent / "bldiff"))
    ap.add_argument("--files", type=int, default=12)
    ap.add_argument("--lines", type=int, default=300)
    ap.add_argument("--reloads", type=int, default=3)
    args = ap.parse_args()
    bldiff = Path(args.bldiff).resolve()
    if not bldiff.is_file():
        print(f"bldiff binary not found: {bldiff} (run `blood build -o bldiff` first)")
        return 2
    if shutil.which("tmux") is None:
        print("SKIP: tmux not available for performance smoke")
        return 0

    with tempfile.TemporaryDirectory(prefix="bldiff-perf-") as td:
        root = Path(td) / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "tester"], cwd=root, check=True)
        old_lines = [f"line {i}\n" for i in range(1, args.lines + 1)]
        new_lines = list(old_lines)
        for i in range(10, args.lines, max(10, args.lines // 6)):
            new_lines[i - 1] = f"changed {i}\n"
        for f in range(args.files):
            (root / f"file{f}.txt").write_text("".join(old_lines))
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)
        for f in range(args.files):
            (root / f"file{f}.txt").write_text("".join(new_lines))

        session = f"bldiff-perf-{os.getpid()}"
        tmux("new-session", "-d", "-s", session, "-x", "120", "-y", "40", "-c", str(root), f"'{bldiff}'")
        try:
            startup = wait_for(session, "modified  file0.txt", 10.0)
            reloads: list[float] = []
            path = root / "file0.txt"
            for i in range(args.reloads):
                text_lines = path.read_text().splitlines(keepends=True)
                text_lines[2] = f"line 3 PERF-{i}\n"
                path.write_text("".join(text_lines))
                reloads.append(wait_for(session, f"PERF-{i}", 5.0))
                time.sleep(0.05)
            tmux("send-keys", "-t", session, "j")
            wait_for(session, "▾ @@", 2.0)
            t0 = time.monotonic()
            tmux("send-keys", "-t", session, "Space", "Space")
            collapse = wait_for(session, "▸ @@", 2.0)
            tmux("send-keys", "-t", session, "Space", "Space")
            expand = wait_for(session, "▾ @@", 2.0)
            _ = t0
        finally:
            tmux("kill-session", "-t", session)

    print(f"fixture: {args.files} files x {args.lines} lines")
    print(f"launch -> first paint: {startup * 1000:.0f} ms")
    if reloads:
        print(
            "auto-reload latency: "
            f"median {statistics.median(reloads) * 1000:.0f} ms, "
            f"min {min(reloads) * 1000:.0f} ms, max {max(reloads) * 1000:.0f} ms"
        )
    print(f"collapse / expand key -> paint: {collapse * 1000:.0f} ms / {expand * 1000:.0f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
