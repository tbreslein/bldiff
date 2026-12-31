#!/usr/bin/env python3
"""Integration checks for bldiff's read-only LSP child verb (`bldiff lsp-query`).

Uses a fake LSP server speaking Content-Length JSON-RPC on stdio over a temp git repo.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

FAKE_SERVER = r'''#!/usr/bin/env python3
import json, os, sys

log_path = os.environ.get("FAKE_LSP_LOG", "")
root_uri = ""
opened = ""
next_id = 1

def send(obj):
    body = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    sys.stdout.buffer.flush()

def log(entry):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

def read_msg():
    headers = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        k, _, v = line.decode("ascii", "replace").partition(":")
        headers[k.strip().lower()] = v.strip()
    n = int(headers.get("content-length", "0"))
    data = sys.stdin.buffer.read(n)
    if not data:
        return None
    return json.loads(data.decode("utf-8"))

while True:
    msg = read_msg()
    if msg is None:
        break
    method = msg.get("method")
    mid = msg.get("id")
    if method == "initialize":
        root_uri = msg.get("params", {}).get("rootUri", "")
        send({"jsonrpc": "2.0", "id": mid, "result": {"capabilities": {"definitionProvider": True, "hoverProvider": True}}})
    elif method == "initialized":
        log({"event": "initialized"})
    elif method == "textDocument/didOpen":
        td = msg.get("params", {}).get("textDocument", {})
        opened = td.get("text", "")
        log({"event": "didOpen", "uri": td.get("uri", ""), "languageId": td.get("languageId", ""), "text": opened})
    elif method == "textDocument/definition":
        pos = msg.get("params", {}).get("position", {})
        log({"event": "definition", "line": pos.get("line"), "character": pos.get("character"), "opened": opened})
        # A server request and notification before the real response exercise client handling.
        send({"jsonrpc": "2.0", "method": "window/logMessage", "params": {"type": 3, "message": "busy"}})
        send({"jsonrpc": "2.0", "id": 77, "method": "workspace/configuration", "params": {"items": [{}, {}]}})
        reply = read_msg()
        log({"event": "configReply", "reply": reply})
        send({"jsonrpc": "2.0", "id": mid, "result": [{
            "uri": root_uri + "/src/target.py",
            "range": {"start": {"line": 2, "character": 4}, "end": {"line": 2, "character": 10}},
        }]})
    elif method == "textDocument/hover":
        pos = msg.get("params", {}).get("position", {})
        log({"event": "hover", "line": pos.get("line"), "character": pos.get("character"), "opened": opened})
        send({"jsonrpc": "2.0", "id": mid, "result": {"contents": {"kind": "markdown", "value": f"**fake docs** L:{pos.get('line')} C:{pos.get('character')}"}}})
    elif mid is not None:
        send({"jsonrpc": "2.0", "id": mid, "result": None})
'''


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bldiff", default=str(Path(__file__).resolve().parent.parent / "bldiff"))
    args = ap.parse_args()
    bldiff = Path(args.bldiff).resolve()
    if not bldiff.is_file():
        print(f"bldiff binary not found: {bldiff} (run `blood build -o bldiff` first)")
        return 2

    with tempfile.TemporaryDirectory(prefix="bldiff-lsp-") as td:
        base = Path(td)
        root = base / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.email", "t@example.test"], cwd=root, check=True)
        subprocess.run(["git", "config", "user.name", "tester"], cwd=root, check=True)
        (root / "src").mkdir()
        (root / "src" / "target.py").write_text("def a():\n    pass\n    def target():\n        pass\n")
        (root / "a.py").write_text("def foo():\n    return 1\n")
        subprocess.run(["git", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=root, check=True)

        server = base / "fake_lsp.py"
        server.write_text(FAKE_SERVER)
        log = base / "lsp.log"
        (root / "bldiff.toml").write_text(
            "[lsp.python]\n"
            f"command = [{json.dumps('python3')}, {json.dumps(str(server))}]\n"
            'extensions = ["py"]\n'
        )
        env = os.environ.copy()
        env["FAKE_LSP_LOG"] = str(log)
        env["PWD"] = str(root)

        def run(*argv: str) -> subprocess.CompletedProcess[str]:
            return subprocess.run([str(bldiff), *argv], cwd=root, env=env, text=True, capture_output=True, timeout=30)

        snap = base / "snap.txt"
        snap.write_text("def foo():\n    return old_snapshot()\n")

        r = run(
            "lsp-query", "--path", "a.py", "--line", "2", "--column", "11",
            "--source-file", str(snap), "--kind", "definition",
        )
        assert r.returncode == 0, (r.returncode, r.stderr)
        res = json.loads(r.stdout)
        assert res["ok"] is True and res["error"] == "", res
        assert len(res["locations"]) == 1, res
        loc = res["locations"][0]
        assert (loc["path"], loc["line"], loc["column"]) == ("src/target.py", 3, 4), loc
        assert "def target():" in loc["text"], loc
        assert not snap.exists(), "child should remove the source snapshot after reading"

        events = [json.loads(line) for line in log.read_text().splitlines()]
        opened = [e for e in events if e["event"] == "didOpen"]
        assert opened and opened[0]["text"] == "def foo():\n    return old_snapshot()\n", opened
        assert opened[0]["uri"] == f"file://{root}/a.py", opened
        assert opened[0]["languageId"] == "python", opened
        defn = [e for e in events if e["event"] == "definition"]
        assert defn and defn[0]["line"] == 1 and defn[0]["character"] == 11, defn
        assert defn[0]["opened"] == "def foo():\n    return old_snapshot()\n", defn
        reply = [e for e in events if e["event"] == "configReply"]
        assert reply and reply[0]["reply"]["result"] == [None, None], reply

        snap2 = base / "snap2.txt"
        snap2.write_text("def foo():\n    return 1\n")
        r = run(
            "lsp-query", "--path", "a.py", "--line", "2", "--column", "2",
            "--source-file", str(snap2), "--kind", "hover",
        )
        assert r.returncode == 0, (r.returncode, r.stderr)
        res = json.loads(r.stdout)
        assert res["ok"] is True and res["hover"] == "**fake docs** L:1 C:2", res

        # Missing server config is a structured ok:false result, not a crash.
        cfg = base / "empty.toml"
        cfg.write_text("[lsp]\nenabled = true\n")
        snap3 = base / "snap3.txt"
        snap3.write_text("x = 1\n")
        r = run(
            "--config", str(cfg), "lsp-query", "--path", "a.py", "--line", "1", "--column", "0",
            "--source-file", str(snap3), "--kind", "hover",
        )
        assert r.returncode == 0, (r.returncode, r.stderr)
        res = json.loads(r.stdout)
        assert res["ok"] is False and "no language server configured" in res["error"], res

        # Bad arguments fail with usage code 2.
        r = run("lsp-query", "--path", "a.py")
        assert r.returncode == 2 and "--source-file" in r.stderr, (r.returncode, r.stderr)

    print("LSP smoke: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
