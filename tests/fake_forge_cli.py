#!/usr/bin/env python3
"""Integration checks for bldiff's fake forge CLI syntax.

Builds no network calls: executable stub gh/glab/tangled scripts on PATH verify
`pr-list`, `current-pr`, and `forge-delete` argument/JSON/error behavior of the
built bldiff binary.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path


def write_stub(path: Path, body: str) -> None:
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run(cmd: list[str], *, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bldiff", default=str(Path(__file__).resolve().parent.parent / "bldiff"))
    args = ap.parse_args()
    bldiff = Path(args.bldiff).resolve()
    if not bldiff.is_file():
        print(f"bldiff binary not found: {bldiff} (run `blood build -o bldiff` first)")
        return 2

    with tempfile.TemporaryDirectory(prefix="bldiff-fake-forge-") as td:
        root = Path(td) / "repo"
        bin_dir = Path(td) / "bin"
        root.mkdir()
        bin_dir.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "tester"], cwd=root, check=True)
        log = Path(td) / "calls.log"

        write_stub(
            bin_dir / "gh",
            f"""#!/bin/sh
printf '%s\\n' "$*" >> "{log}"
case "$*" in
  *"auth status"*) exit 0 ;;
  *"pr list"*) printf '%s\\n' '[{{"number":7,"title":"Fix bug","headRefName":"feat","baseRefName":"main","author":{{"login":"alice"}}}}]' ;;
  *"pr view"*) printf '%s\\n' '{{"number":7,"title":"Fix bug","headRefName":"feat","baseRefName":"main","author":{{"login":"alice"}}}}' ;;
  *"api user"*) printf 'alice\\n' ;;
  *"pulls/comments/c1"*) exit 0 ;;
  *) echo "unexpected gh args: $*" >&2; exit 1 ;;
esac
""",
        )
        write_stub(
            bin_dir / "glab",
            f"""#!/bin/sh
printf '%s\\n' "$*" >> "{log}"
case "$*" in
  *"auth status"*) exit 0 ;;
  *"mr list"*) printf '%s\\n' '[{{"iid":9,"title":"Merge me","source_branch":"feat","target_branch":"main","author":{{"username":"bob"}}}}]' ;;
  *"mr view"*) printf '%s\\n' '{{"iid":9,"title":"Merge me","source_branch":"feat","target_branch":"main","author":{{"username":"bob"}}}}' ;;
  *"api user"*) printf '{{"username":"bob"}}\\n' ;;
  *"notes/c9"*) echo "note is gone" >&2; exit 1 ;;
  *) echo "unexpected glab args: $*" >&2; exit 1 ;;
esac
""",
        )
        write_stub(
            bin_dir / "tangled",
            f"""#!/bin/sh
printf '%s\\n' "$*" >> "{log}"
exit 1
""",
        )

        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

        def bldiff_run(*argv: str) -> subprocess.CompletedProcess[str]:
            return run([str(bldiff), *argv], cwd=root, env=env)

        # GitHub PR listing with filter/JSON; verify both parser output and child args.
        r = bldiff_run("pr-list", "--gh", "--filter", "mine")
        assert r.returncode == 0, (r.returncode, r.stderr)
        payload = json.loads(r.stdout)
        assert payload["error"] == "" and len(payload["items"]) == 1, payload
        pr = payload["items"][0]
        assert (pr["id"], pr["title"], pr["source"], pr["target"], pr["author"]) == (
            "7", "Fix bug", "feat", "main", "alice"
        ), pr

        # GitLab MR listing with review filter.
        r = bldiff_run("pr-list", "--glab", "--filter", "review")
        assert r.returncode == 0, (r.returncode, r.stderr)
        payload = json.loads(r.stdout)
        assert payload["error"] == "" and payload["items"][0]["id"] == "9", payload

        # Current-PR resolution returns one-item JSON list (empty when absent; stub always has one).
        r = bldiff_run("current-pr", "--gh")
        assert r.returncode == 0, (r.returncode, r.stderr)
        payload = json.loads(r.stdout)
        assert len(payload["items"]) == 1 and payload["items"][0]["id"] == "7", payload

        # Forge delete success and failure exit codes/stderr.
        r = bldiff_run("forge-delete", "--gh", "--pr-id", "7", "--comment-id", "c1")
        assert r.returncode == 0, (r.returncode, r.stderr)
        r = bldiff_run("forge-delete", "--glab", "--pr-id", "9", "--comment-id", "c9")
        assert r.returncode == 1 and "note is gone" in r.stderr, (r.returncode, r.stderr)

        # Bad arguments fail with usage code 2 and do not invoke stubs.
        r = bldiff_run("pr-list", "--gh")
        assert r.returncode == 2 and "--filter" in r.stderr, (r.returncode, r.stderr)

        calls = log.read_text()
        assert "pr list --state open --limit 100" in calls and "--author @me" in calls, calls
        assert "--reviewer=@me" in calls and "mr list" in calls, calls
        assert "pr view --json" in calls and "pulls/comments/c1" in calls and "--method DELETE" in calls, calls
        assert "notes/c9" in calls, calls

    print("fake forge CLI integration: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
