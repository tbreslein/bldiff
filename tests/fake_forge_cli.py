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

        create_counter = Path(td) / "glab-create-count"
        write_stub(
            bin_dir / "gh",
            f"""#!/bin/sh
printf '%s\\n' "$*" >> "{log}"
case "$*" in
  *"auth status"*) exit 0 ;;
  *"pr list"*) printf '%s\\n' '[{{"number":7,"title":"Fix bug","headRefName":"feat","baseRefName":"main","author":{{"login":"alice"}}}}]' ;;
  *"pr view"*) printf '%s\\n' '{{"number":7,"title":"Fix bug","headRefName":"feat","baseRefName":"main","author":{{"login":"alice"}}}}' ;;
  *"api user"*) printf 'alice\\n' ;;
  *"api graphql"*) exit 0 ;;
  *"repo view"*) printf 'alice/proj\\n' ;;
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
  *"merge_requests/9/diffs"*) printf '%s\\n' '[{{"old_path":"a.txt","new_path":"a.txt"}}]' ;;
  *"note draft create"*)
    n=$(cat "{create_counter}" 2>/dev/null || echo 0)
    n=$((n + 1))
    echo "$n" > "{create_counter}"
    if [ "$n" -eq 2 ]; then
      echo "simulated draft create failure" >&2
      exit 1
    fi
    exit 0 ;;
  *"note draft publish"*) exit 0 ;;
  *"mr approve"*) exit 0 ;;
  *"discussions/disc1"*) exit 0 ;;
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
        env["PWD"] = str(root)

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

        # Resolve/unresolve CLI paths for GitLab and GitHub GraphQL.
        r = bldiff_run("forge-resolve", "--glab", "--pr-id", "9", "--thread-id", "disc1", "--root-id", "11", "--resolved", "true")
        assert r.returncode == 0, (r.returncode, r.stderr)
        r = bldiff_run("forge-resolve", "--gh", "--pr-id", "7", "--thread-id", "PRRT_1", "--root-id", "c1", "--resolved", "false")
        assert r.returncode == 0, (r.returncode, r.stderr)
        r = bldiff_run("forge-resolve", "--tangled", "--pr-id", "5", "--thread-id", "t1", "--root-id", "c1", "--resolved", "true")
        assert r.returncode == 1 and "Tangled" in r.stderr, (r.returncode, r.stderr)

        # GitLab draft posting retries after a midway create failure without duplicating comments.
        sub_dir = root / ".git" / "bldiff" / "submissions"
        sub_dir.mkdir(parents=True, exist_ok=True)
        submission = {
            "id": 1, "branch": "main", "base": "HEAD", "head": "worktree", "head_short": "abc",
            "comments": [
                {"id": 1, "file": "a.txt", "side": "New", "start_line": 1, "end_line": 1,
                 "kind": "Comment", "body": "first", "quote": ["a"], "sealed": True},
                {"id": 2, "file": "a.txt", "side": "New", "start_line": 2, "end_line": 2,
                 "kind": "Comment", "body": "second", "quote": ["b"], "sealed": True},
            ],
            "session": "uncommitted", "retired": False,
        }
        (sub_dir / "000001.json").write_text(json.dumps(submission))
        r = bldiff_run("submit", "--glab", "--state", "comment", "--branch", "main", "--session", "uncommitted")
        assert r.returncode == 1 and "simulated draft create failure" in r.stderr, (r.returncode, r.stderr)
        attempt = root / ".git" / "bldiff" / "forge-attempts" / "glab-1.json"
        assert attempt.is_file() and json.loads(attempt.read_text())["created"] == [0], attempt.read_text()
        r = bldiff_run("submit", "--glab", "--state", "comment", "--branch", "main", "--session", "uncommitted")
        assert r.returncode == 0, (r.returncode, r.stderr)
        assert "submitted submission #1 to glab (2 comment(s))" in r.stdout, r.stdout
        calls_after = log.read_text()
        creates = [line for line in calls_after.splitlines() if "note draft create" in line]
        assert len(creates) == 3, creates  # first, failed second, retried second
        publishes = [line for line in calls_after.splitlines() if "note draft publish" in line]
        assert len(publishes) == 1, publishes

        # Scope falls back to the saved per-branch view when no TUI is listening.
        view_dir = root / ".git" / "bldiff" / "views"
        view_dir.mkdir(parents=True, exist_ok=True)
        saved_view = {
            "mode": "branch_pair", "a": "main", "b": "feat",
            "pull_id": "7", "pull_title": "Fix bug",
            "pull_source": "feat", "pull_target": "main", "pull_author": "alice",
        }
        (view_dir / "main.json").write_text(json.dumps(saved_view))
        r = bldiff_run("scope", "--json")
        assert r.returncode == 0, (r.returncode, r.stderr)
        assert json.loads(r.stdout) == saved_view, r.stdout
        r = bldiff_run("scope")
        assert r.returncode == 0 and "PR #7 — Fix bug (feat → main) by alice" in r.stdout, (r.returncode, r.stdout, r.stderr)
        (view_dir / "main.json").unlink()
        r = bldiff_run("scope", "--json")
        assert r.returncode == 0, (r.returncode, r.stderr)
        assert json.loads(r.stdout)["mode"] == "uncommitted", r.stdout

        # Bad arguments fail with usage code 2 and do not invoke stubs.
        r = bldiff_run("pr-list", "--gh")
        assert r.returncode == 2 and "--filter" in r.stderr, (r.returncode, r.stderr)
        r = bldiff_run("scope", "--bogus")
        assert r.returncode == 2 and "--json" in r.stderr, (r.returncode, r.stderr)

        calls = log.read_text()
        assert "pr list --state open --limit 100" in calls and "--author @me" in calls, calls
        assert "--reviewer=@me" in calls and "mr list" in calls, calls
        assert "pr view --json" in calls and "pulls/comments/c1" in calls and "--method DELETE" in calls, calls
        assert "notes/c9" in calls, calls
        assert "discussions/disc1 --method PUT --field resolved=true" in calls, calls
        assert "unresolveReviewThread" in calls and "threadId=PRRT_1" in calls, calls

    print("fake forge CLI integration: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
