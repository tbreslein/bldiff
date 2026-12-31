#!/usr/bin/env python3
"""Build an offline Blood package cache from a Blood source checkout + package.lock.

Used by flake.nix so Nix builds/tests never fetch first-party Blood packages.
Usage: gen_pkg_cache.py <blood-source-root> <package.lock> <cache-dir>
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import sys

IV = [
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
]
PERM = [2, 6, 3, 10, 7, 0, 4, 13, 1, 11, 12, 5, 9, 14, 15, 8]
CHUNK_START, CHUNK_END, ROOT = 1, 2, 8
DERIVE_KEY_CONTEXT, DERIVE_KEY_MATERIAL = 32, 64


def _rotr(x: int, n: int) -> int:
    return ((x >> n) | ((x << (32 - n)) & 0xFFFFFFFF)) & 0xFFFFFFFF


def _g(state: list[int], a: int, b: int, c: int, d: int, mx: int, my: int) -> None:
    state[a] = (state[a] + state[b] + mx) & 0xFFFFFFFF
    state[d] = _rotr(state[d] ^ state[a], 16)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] = _rotr(state[b] ^ state[c], 12)
    state[a] = (state[a] + state[b] + my) & 0xFFFFFFFF
    state[d] = _rotr(state[d] ^ state[a], 8)
    state[c] = (state[c] + state[d]) & 0xFFFFFFFF
    state[b] = _rotr(state[b] ^ state[c], 7)


def _compress(cv: list[int], block: bytes, block_len: int, flags: int) -> list[int]:
    words = list(struct.unpack("<16I", block.ljust(64, b"\0")))
    state = list(cv) + IV[:4] + [0, 0, block_len, flags]
    for round_index in range(7):
        _g(state, 0, 4, 8, 12, words[0], words[1])
        _g(state, 1, 5, 9, 13, words[2], words[3])
        _g(state, 2, 6, 10, 14, words[4], words[5])
        _g(state, 3, 7, 11, 15, words[6], words[7])
        _g(state, 0, 5, 10, 15, words[8], words[9])
        _g(state, 1, 6, 11, 12, words[10], words[11])
        _g(state, 2, 7, 8, 13, words[12], words[13])
        _g(state, 3, 4, 9, 14, words[14], words[15])
        if round_index != 6:
            words = [words[i] for i in PERM]
    return [state[i] ^ state[i + 8] for i in range(8)] + [
        state[i + 8] ^ cv[i] for i in range(8)
    ]


def _blake3_32(data: bytes, key: list[int] | None = None, flags: int = 0) -> bytes:
    assert len(data) <= 1024
    cv = list(key) if key is not None else IV[:8]
    blocks = [data[i:i + 64] for i in range(0, len(data), 64)] or [b""]
    for i, block in enumerate(blocks):
        block_flags = flags
        if i == 0:
            block_flags |= CHUNK_START
        if i == len(blocks) - 1:
            block_flags |= CHUNK_END | ROOT
        out = _compress(cv, block, len(block), block_flags)
        if i == len(blocks) - 1:
            return struct.pack("<8I", *out[:8])
        cv = out[:8]
    raise AssertionError("unreachable")


def derive_key(context: str, material: bytes) -> str:
    context_key = _blake3_32(context.encode(), flags=DERIVE_KEY_CONTEXT)
    key_words = list(struct.unpack("<8I", context_key))
    return _blake3_32(material, key=key_words, flags=DERIVE_KEY_MATERIAL).hex()


def pack_strs(values: list[str]) -> bytes:
    def varint(n: int) -> bytes:
        out = bytearray()
        while n >= 128:
            out.append((n & 0x7F) | 0x80)
            n >>= 7
        out.append(n)
        return bytes(out)

    def pack_str(value: str) -> bytes:
        data = value.encode()
        if len(data) < 128:
            return bytes([len(data)]) + data
        return varint(len(data)) + data

    return varint(len(values)) + b"".join(pack_str(v) for v in values)


def main() -> int:
    source, lock_path, cache = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(cache, exist_ok=True)
    lock = open(lock_path, encoding="utf-8").read()

    for match in re.finditer(r"LockedDep \{(.*?)\n    \}", lock, re.S):
        body = match.group(1)
        fields = dict(re.findall(r'(\w+): "([^"]*)"', body))
        name = fields["name"]
        url = fields["url"]
        path = fields.get("path", "")
        digest = fields["hash"]
        commit = fields.get("commit") or fields.get("rev", "")
        rev = fields.get("rev") or commit

        src = os.path.join(source, path)
        dst = os.path.join(cache, digest.removeprefix("blake3:"))
        for root, dirs, files in os.walk(src):
            rel = os.path.relpath(root, src)
            dirs[:] = [
                d for d in dirs
                if not os.path.isfile(os.path.join(root, d, "package.blood"))
            ]
            target = dst if rel == "." else os.path.join(dst, rel)
            os.makedirs(target, exist_ok=True)
            for filename in files:
                shutil.copyfile(
                    os.path.join(root, filename), os.path.join(target, filename)
                )

        git_id = derive_key("blood.pkg.git.v3", pack_strs([
            url, rev, path, digest,
        ]))
        with open(os.path.join(cache, f".git-{git_id}"), "w") as f:
            f.write(git_id)

        ws_id = derive_key("blood.pkg.ws-member.v2", pack_strs([
            url, commit, name,
        ]))
        with open(os.path.join(cache, f".ws-{ws_id}"), "w") as f:
            f.write(f"{ws_id}\n{path}\n")

        ref = fields.get("ref", "")
        if ref.startswith("refs/tags/"):
            tag_id = derive_key("blood.pkg.tag.v1", pack_strs([
                url, ref, commit,
            ]))
            with open(os.path.join(cache, f".tag-{tag_id}"), "w") as f:
                f.write(tag_id)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
