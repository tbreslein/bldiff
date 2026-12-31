#!/usr/bin/env python3
"""PTY host-loop smoke test through tmux.

Build first (`blood build -o bldiff`), then run:
  python3 tests/pty_smoke.py [--bldiff PATH]

Exercises the real terminal host loop: collapse summary box, auto-refresh on
worktree/untracked drift, resize/sidebar hiding, background forge child jobs
with a fake slow `gh`, and editor suspend/reopen.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def wait_for(session: str, needle: str, timeout: float = 5.0) -> str:
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        last = capture(session)
        if needle in last:
            return last
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {needle!r}; last screen:\n{last}")


def capture(session: str) -> str:
    return subprocess.run(
        ["tmux", "capture-pane", "-p", "-t", session],
        text=True, capture_output=True, check=False,
    ).stdout


def tmux(*args: str) -> None:
    r = subprocess.run(["tmux", *args], text=True, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"tmux {' '.join(args)} failed: {r.stderr}")


def send(session: str, key: str) -> None:
    tmux("send-keys", "-t", session, key)


def write_exec(path: Path, body: str) -> None:
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bldiff", default=str(Path(__file__).resolve().parent.parent / "bldiff"))
    args = ap.parse_args()
    bldiff = Path(args.bldiff).resolve()
    if not bldiff.is_file():
        print(f"bldiff binary not found: {bldiff} (run `blood build -o bldiff` first)")
        return 2
    if shutil.which("tmux") is None:
        print("SKIP: tmux not available for PTY smoke test")
        return 0

    with tempfile.TemporaryDirectory(prefix="bldiff-pty-") as td:
        base = Path(td)
        root = base / "repo"
        root.mkdir()
        bin_dir = base / "bin"
        bin_dir.mkdir()
        editor_log = base / "editor.log"
        fake_editor = base / "fake-editor.sh"
        write_exec(fake_editor, f"#!/bin/sh\nprintf '%s\\n' \"$*\" > \"{editor_log}\"\nexit 0\n")
        write_exec(bin_dir / "gh", """#!/bin/sh
case "$*" in
  *"auth status"*) exit 0 ;;
  *"pr view"*) sleep 0.8; printf '%s\\n' '{"number":7,"title":"Fix bug","headRefName":"feat","baseRefName":"main","author":{"login":"me"}}' ;;
  *"pulls/7/comments"*) printf '[]\\n' ;;
  *"api user"*) printf 'me\\n' ;;
  *) exit 1 ;;
esac
""")

        fake_lsp = base / "fake_lsp.py"
        lsp_log = base / "lsp.log"
        fake_lsp.write_text("""import json, os, sys
root_uri = ""
log_path = os.environ.get("FAKE_LSP_LOG", "")
def log(entry):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\\n")
def send(obj):
    body = json.dumps(obj).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\\r\\n\\r\\n".encode() + body)
    sys.stdout.buffer.flush()
def read_msg():
    h = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line or line in (b"\\r\\n", b"\\n"): break
        k, _, v = line.decode().partition(":")
        h[k.strip().lower()] = v.strip()
    n = int(h.get("content-length", "0"))
    data = sys.stdin.buffer.read(n)
    return json.loads(data) if data else None
while True:
    msg = read_msg()
    if msg is None: break
    m, mid = msg.get("method"), msg.get("id")
    if m == "initialize":
        log("initialize")
        root_uri = msg.get("params", {}).get("rootUri", "")
        send({"jsonrpc": "2.0", "id": mid, "result": {"capabilities": {"definitionProvider": True, "hoverProvider": True}}})
        send({"jsonrpc": "2.0", "method": "$/progress", "params": {"token": "idx", "value": {"kind": "begin", "title": "Indexing"}}})
    elif m == "initialized":
        log("initialized")
    elif m == "textDocument/didOpen":
        log("didOpen")
    elif m == "textDocument/didChange":
        log("didChange")
    elif m == "textDocument/hover":
        log("hover")
        send({"jsonrpc": "2.0", "method": "$/progress", "params": {"token": "idx", "value": {"kind": "end"}}})
        send({"jsonrpc": "2.0", "id": mid, "result": {"contents": {"kind": "markdown", "value": "FAKE LSP DOCS"}}})
    elif m == "textDocument/definition":
        log("definition")
        send({"jsonrpc": "2.0", "id": mid, "result": {"uri": root_uri + "/a.txt", "range": {"start": {"line": 29, "character": 0}, "end": {"line": 29, "character": 1}}}})
    elif mid is not None:
        send({"jsonrpc": "2.0", "id": mid, "result": None})
""")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "tester"], cwd=root, check=True)
        old = "".join(f"line {i}\n" for i in range(1, 41))
        new_lines = []
        for i in range(1, 41):
            if i == 5:
                new_lines.append("changed five\n")
            elif i == 30:
                new_lines.append("changed thirty\n")
            else:
                new_lines.append(f"line {i}\n")
        new = "".join(new_lines)
        (root / "a.txt").write_text(old)
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)
        (root / "a.txt").write_text(new)
        state_dir = root / ".git" / "bldiff" / "branches"
        state_dir.mkdir(parents=True)
        state = {
            "next_id": 2,
            "comments": [{
                "id": 1, "file": "a.txt", "side": "New", "start_line": 5, "end_line": 5,
                "kind": "Question", "body": "seeded ask", "quote": ["changed five"], "sealed": False,
            }],
        }
        (state_dir / "main.json").write_text(json.dumps(state))
        (root / ".git" / "bldiff" / "forge").write_text("gh\n")
        lsp_cfg = base / "lsp.toml"
        lsp_cfg.write_text(
            f'[lsp.txt]\ncommand = ["python3", "{fake_lsp}"]\nextensions = ["txt"]\n'
        )

        session = f"bldiff-smoke-{os.getpid()}"
        env_cmd = (
            f"env PATH='{bin_dir}:{os.environ.get('PATH', '')}' "
            f"FAKE_LSP_LOG='{lsp_log}' "
            f"VISUAL='{fake_editor}' EDITOR='{fake_editor}' '{bldiff}' --config '{lsp_cfg}'"
        )
        tmux("new-session", "-d", "-s", session, "-x", "100", "-y", "40", "-c", str(root), env_cmd)
        try:
            wait_for(session, "a.txt", 5.0)
            # The configured LSP server starts eagerly for a diff file and its progress shows
            # above the regular footer.
            wait_for(session, "Indexing", 5.0)
            # Cursor starts on the file header; move to hunk 0 and collapse it.
            send(session, "j")
            send(session, "Space")
            send(session, "Space")
            wait_for(session, "hidden: 1x ask", 2.0)
            screen = capture(session)
            assert "▸ @@" in screen, screen
            assert "seeded ask" not in screen, screen
            # Expand restores the seeded ask box.
            send(session, "Space")
            send(session, "Space")
            wait_for(session, "seeded ask", 2.0)

            # Read-only LSP: K hovers a symbol (picker for multiple tokens), D jumps to definition.
            for _ in range(5):
                send(session, "j")
            send(session, "w")
            send(session, "K")
            wait_for(session, "FAKE LSP DOCS", 6.0)
            send(session, "q")
            send(session, "g")
            send(session, "d")
            wait_for(session, "definition: a.txt:30", 6.0)
            events = [json.loads(line) for line in lsp_log.read_text().splitlines()]
            assert events.count("initialize") == 1, events
            assert events.count("didOpen") == 1 and events.count("didChange") == 1, events
            assert events.count("hover") == 1 and events.count("definition") == 1, events
            send(session, "g")
            send(session, "g")

            # Auto-refresh: edit a nearby context line; no `r` pressed.
            lines = (root / "a.txt").read_text().splitlines(keepends=True)
            lines[2] = "line 3 LIVE\n"
            (root / "a.txt").write_text("".join(lines))
            wait_for(session, "LIVE", 4.0)
            # Auto-refresh notices a brand new untracked file after the 2s status throttle.
            (root / "new.txt").write_text("brand new\n")
            time.sleep(2.7)
            send(session, "G")
            wait_for(session, "new.txt", 3.0)

            # Resize narrow hides the sidebar; resizing back restores it.
            tmux("resize-window", "-t", session, "-x", "40", "-y", "20")
            time.sleep(0.3)
            narrow = capture(session)
            assert "Review 0/" not in narrow, narrow
            assert "changed five" in narrow or "line 5" in narrow, narrow
            tmux("resize-window", "-t", session, "-x", "100", "-y", "40")
            wait_for(session, "Review 0/", 3.0)

            # Background forge resolve+sync child: slow fake gh keeps the TUI responsive and
            # the spinner/status visible before the sync completes.
            send(session, "Y")
            wait_for(session, "Resolving current PR on gh", 3.0)
            wait_for(session, "synced PR comments", 6.0)

            # Editor suspend/reopen through the real host loop.
            send(session, "Space")
            send(session, "e")
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and not editor_log.exists():
                time.sleep(0.05)
            if not editor_log.exists():
                raise AssertionError("fake editor was not invoked; screen:\n" + capture(session))
            assert "a.txt" in editor_log.read_text() or "new.txt" in editor_log.read_text()
            wait_for(session, "Review 0/", 3.0)
        finally:
            subprocess.run(["tmux", "kill-session", "-t", session], capture_output=True)
            if shutil.which("tmux") is not None:
                subprocess.run(["tmux", "start-server"], capture_output=True)

    print("PTY smoke: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
