---
name: bldiff blood version update
description: Update bldiff's pinned Blood toolchain — bump flake pins, migrate manifests/locks and TUI/FFI APIs, fix compile breakages, and report std-lib opportunities. Use for Blood version bumps in this repo or when /update-blood delegates to it.
---

# bldiff Blood version update

Inputs: TARGET is the Blood version to move to (if absent, read the latest release tag from https://api.github.com/repos/anomalyco/blood/releases/latest and strip the leading `v`). If /update-blood delegated to you, it supplies TARGET, the extracted Blood source path (with `releases/` notes), the old-skill path, and the updated skill path. Otherwise load the `blood` skill at `~/gearflake/dotfiles/opencode/skills/blood/SKILL.md` and fetch the vTARGET release archive for its release notes. When present, the cache directory `~/Projects/.blood-versions/vTARGET/` holds `source/` release notes, `old-skill/`, `signatures.txt` and `api-diff.txt` for analysis.

Before changing anything, compare the old skill (or the previously pinned version's docs) with the updated skill and read the release notes. Work only in this repository. Check `git status` first and never commit pre-existing unrelated changes.

This repo has no `AGENTS.md`. `README.org` and `DESIGN.org` are the design docs; `HANDOFF.md` is an older unrelated handoff — do not overwrite it, only note stale pin claims if relevant.

If the orchestrator supplied cached hashes (`$HOME/Projects/.blood-versions/vTARGET/pins.env`), run `~/gearflake/scripts/bump-blood-flake.sh <TARGET> .` from this repo root instead of editing `flake.nix` by hand. Otherwise bump the Blood pin in `flake.nix` directly:
- set `version = "TARGET"`
- refresh `sourceHash` with `nix store prefetch-file --unpack --json https://github.com/anomalyco/blood/archive/refs/tags/vTARGET.tar.gz`
- refresh each release asset hash (`macos-arm64`, `linux-x86_64`, `linux-arm64`) with `nix store prefetch-file --json <url>`
- keep SRI `sha256-...` format; leave unrelated dependencies unchanged
- update `flake.lock` only if an input changed

## Verify and fix

Root package: `package.blood`, `package.lock` (`tui`, `terminal`, `ui.tokens`, `fuzzy`, `diff`, `git`, `git.config`). Verify from the repo root:

```sh
nix develop --command env BLOOD_TOOLCHAIN=local blood check
nix develop --command env BLOOD_TOOLCHAIN=local blood test   # 147 tests, headless, no pty needed
```

Expected bump breakages: manifest changes (e.g. required `Grant` `source` field, changed dep caps/FFI/callbacks), stale `package.lock` ref pins for the Blood tag, and removed/changed `tui`/`terminal`/`ui.tokens`/`git` APIs. Fix minimally.

Refresh the lock after manifest changes with `blood pkg update` (or `blood pkg lock`); if the network is unavailable, `blood pkg lock --offline` works when the dependency already ships with the local Blood toolchain. A newly direct dep needs its `ref: "refs/tags/vTARGET"` pin in `package.lock`.

Update factual pin mentions in `README.org` (dependency tag note) and `DESIGN.org` only when needed; leave unrelated prose alone.

Commit the bump and breakage fixes only, staging explicit paths (never `git add -A` over unrelated dirty files). Use a clear message naming the Blood version.

Push only when the commit contains nothing beyond the version bump, repo-required bump bookkeeping, and breakage fixes. Use plain `git push` (git rejects non-fast-forward pushes by default; there is no `--ff-only` push option). If you changed scope, applied refactors, or left required repo bump work undone, do not push; report exactly what remains.

Read-only analysis (do not apply): compare the previously pinned Blood version with TARGET using the release notes and old-vs-new skill diff, then inspect this repo for concrete useful standard-library or language changes — a new std function replacing hand-written code, a new feature simplifying code or removing a workaround, or changed/removed API behavior the project uses. Cite file paths and line numbers, explain the change and benefit, and state explicitly when there are none.

Specific focus: new `git.config` lexer opportunities, terminal hazard escaping for synced PR comments/diff text rendered in the TUI, and text/encoding std helpers replacing hand-rolled parsers/encoders. Verify before suggesting that the new API actually covers the current behavior.

Report back: check/test commands and results, breakage fixes made, commit hash and push status (or why not pushed and what remains), and the read-only std-lib/language findings.
