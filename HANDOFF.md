# bldiff handoff — next task: tree-sitter semantic anchors

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.25** via flake + `package.lock`). The repo is at commit
`0eeb8db` on `main` (working tree clean, ahead of `origin/main` by 5 commits,
not pushed; tag `v0.2.1` predates the forge/thread/skill commit; `package.blood`
version is `0.2.1`).

Read `README.org` first, then `DESIGN.org` — especially §4 (comment anchors),
§8 (TUI), §9 (roadmap/next task), §11 (open questions), §12 (status/gaps),
§14 (config).

## Current state

Repo layout (all Blood source at the package root):

- `model.blood` + `model_tests.blood` — `Kind` (`Todo`, `Question`, `Comment`),
  `Side`, `Comment`, `StateData`, `Submission`, `render_markdown` (payload tags
  `[todo]`, `[question]`, `[comment]`).
- `repo.blood` + `repo_tests.blood` — eleven scopes via bundled `pkg/git`,
  `load_review`, row building (`build_patch`, `Assembler`), quote-backed
  `relocate` (the function this task replaces behind the same API), commit and
  branch pickers.
- `store.blood` + `store_tests.blood` — `.git/bldiff/` state, submissions,
  per-consumer cursors (`agent`, `gh`, `glab`, `tangled`), `.git/bldiff/forge`,
  `clear_state`, `seal_drafts` (skips stale ids).
- `ipc.blood` — per-repo Unix socket (`show`, `next`, `ping`).
- `config.blood` + `config_tests.blood` — TOML-subset discovery, `[colors]`,
  `[keys]`, `[ui] reply_indent`, `load_config`.
- `keys.blood` + `keys_tests.blood` — command registry, default keymap, key
  sequence parsing/matching, keybind chains.
- `input.blood` + `input_tests.blood` — readline layer and kill ring.
- `editor.blood` + `editor_tests.blood` — `$EDITOR` discovery/argv/process and
  temp-file body roundtrip.
- `forge.blood` + `forge_tests.blood` — GitHub/GitLab/Tangled CLI command
  builders, auth/PR/thread/comment APIs, `bldiff submit`, PR/thread JSON
  parsers, reply/edit.
- `skill.blood` + `skill_tests.blood` — embedded markdown agent skill
  printed by `bldiff skill`.
- `app.blood` + `app_tests.blood` — `Ui`, data-driven key dispatch, command
  palette, keybind list, search, comment drafts/editing/deleting, stale
  comments, `[comment]` kind (`c`), comment and PR-thread selection,
  collapse/reply/edit, PR scopes/forge/PR pickers, centering, pickers,
  wrapping, `build_lines`, `paint`.
- `main.blood` — CLI (`show`, `next`, `wait [--json]`, `submit
  [--gh|--glab|--tangled]`, `skill`, `--config`), TUI host loop and
  editor suspend/reopen.
- `example-config/bldiff.toml` — gruvsimple palette (comment colors, cursor
  line `#3c3836`), `[ui] reply_indent = 4`, and `[keys]` mirroring every
  default normal-mode keybind (`[`/`]` navigation chain move + `center`).

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 43 tests, all pass
blood build -o bldiff
./bldiff --version   # 0.2.1
```

Useful facts:

- `package.lock` pins Blood `v0.0.25`
  (`427981f4d5a53da52eaa1f70b75170bd23c2de46`) and currently locks only
  `tui`, `fuzzy`, `git` (plus transitive `ansi`, `diff`, `terminal`,
  `ui.doc`, `ui.tokens`, `walk`). **`pkg/tree_sitter` and `pkg/grammar` are not
  in `package.lock` yet**; check whether adding them is possible/needed before
  editing deps (`blood pkg info tree_sitter grammar`, cache/source availability).
  A matching Blood `v0.0.25` source checkout with `pkg/tree_sitter/` and
  `pkg/grammar/` was present during the previous session under
  `/private/var/folders/q3/p2wf0z757x16cjglgl1ccnlm0000gn/T/opencode/blood-v0.0.25`
  (or fetch the same tag); read `pkg/tree_sitter` and `pkg/grammar` APIs
  there. Do not hand-edit hashes; use the Blood package tooling and verify
  `blood pkg fetch` if the lock changes.
- Tests are headless; there is **no pty** in the agent sandbox. UI tests drive
  `Ui` and `on_key`; forge tests cover pure argv/JSON parsers and fake CLI
  flows; real forge auth/network is not available here.
- `blood lint` has advisory warnings (silent catches, some clone/unused-needs
  advice); not errors.
- Blood traps: no `let mut`, `str` has no `+`, functions declare
  `needs { service }` / `fails { error }` for everything they call/raise,
  pattern binds can't be `mut`, moving out of a mut parameter field must be
  put back on every exit path, `mut x: T` method receivers, `.Some` often
  needs an expected type. Load the Blood skill; `blood guide` / `blood show
  --docs` help.

## Next task: semantic anchors (Design §4 C, §9 Next)

Goal: add an optional tree-sitter semantic anchor alongside the existing quote
fallback so a comment survives moves/edits inside its enclosing function/range,
and falls back to the quote whenever the semantic anchor cannot be applied.

Current anchor/state today:

- `Comment` in `model.blood` stores `file`, `side`, `start_line`, `end_line`,
  `kind`, `body`, `quote`, `sealed`, `id`; JSON derives are additive-unfriendly
  only if you make new fields required. Use optional fields with defaults
  (`Option<...>` / default values) so old branch state and sealed submissions
  still decode; add tests for old JSON without the new fields.
- `relocate(rv: Review, c: Comment) -> Option<(u64, u64, u64)>` in `repo.blood`
  is the single relocation entry point (called from `app.blood`'s
  `relocate_all`). It currently scans `Review.rows` for matching quoted lines
  on the same file/side.
- `load_review` in `repo.blood` currently assembles file patches from old and
  new blobs but does not keep full file text in `Review`. Tree-sitter needs
  source text for the changed files (old-side snapshot for `Old`, new-side
  snapshot for `New`), so capture per-file old/new snapshots (or a compact
  relocation context) during `load_review`; parse only changed files, once per
  reload, and cache per-file parse/tree data for all comments on that file.
  Keep `Review`/`Comment` changes backward-compatible for tests constructing
  literals (`repo_tests.blood`, `app_tests.blood` build `Review` literals).
- Decide the semantic anchor payload: likely language/grammar id + enclosing
  definition node kind/name (or stable symbol path) + node range/line offset of
  the anchor inside the node, plus keep `quote`. Define what happens for
  unsupported extensions/languages, parse errors, top-level/no enclosing node,
  rename/removal, and ranges spanning nodes. Prefer a small additive struct on
  `Comment`, e.g. optional semantic fields or an `Option<SemanticAnchor>`, and
  document the schema choice in DESIGN §4/§11.
- Relocation order: try semantic anchor against the new snapshot when present
  (find matching node by kind/name/symbol/range; map the old line/byte offset
  inside the node into the new node's line range, clamped to the range); if no
  semantic match, fall back to the existing quote relocation; if both fail,
  stale as today. Old comments with no semantic fields must behave exactly as
  today (quote-only).
- Comments created/edited in the TUI should capture semantic anchor metadata
  from the current review snapshot when available (new side from worktree/HEAD
  text; old side from old blob). Relocation should also fill/refresh the
  semantic anchor when a comment was quote-only and now parses, safely.
- Consider `pkg/grammar` grammars available in Blood 0.0.25 (inspect package
  README/source for supported languages and FFI/runtime requirements). If
  adding `tree_sitter`/`grammar` deps is blocked or grammar support is too
  narrow, pick a graceful path: e.g. implement the optional anchor model and
  relocation plumbing with supported grammars only, leaving unsupported
  languages quote-only; document the exact scope and dependency state in
  DESIGN/README/HANDOFF. Do not break the current 43-test baseline.

Acceptance/tests to add (headless in `repo_tests.blood` / `model_tests.blood`
or a small `anchor` test file):

1. Existing JSON (branch state and sealed submission) without semantic fields
   decodes and relocates by quote unchanged.
2. New JSON round-trips semantic anchor fields with defaults.
3. A comment inside a function still relocates to the moved line when lines
   above it shift or the quoted text changes inside the same function/node.
4. Renaming/removing the enclosing symbol falls back to the quote when the
   quote still exists; if neither exists it is stale (`.None`).
5. Unsupported file type / parse failure / top-level line with no enclosing
   node falls back gracefully to quote relocation.
6. Both sides (`Side.Old` and `Side.New`), ranges, and multiple comments on one
   file behave sensibly; parse caching is per changed file.
7. All existing 43 tests stay green; `blood check`, `blood test`,
   `blood build -o bldiff` pass.

Also update `DESIGN.org` (§4 finalize C decision/schema, §9 mark next task,
§11 schema evolution, §12 status/known gaps), `README.org` status/behavior if
user-visible, and refresh this `HANDOFF.md` for the following task. Keep
`README.org` tests/docs accurate. Commit your work (do not tag unless asked).

## Backlog after semantic anchors

In rough priority order (details in DESIGN §9, §11, §12, §13):

1. Manual re-anchoring for stale comments (small follow-up).
2. Tune `bldiff skill` / markdown wording with real harnesses; concrete
   opencode slash-command example.
3. Forge refinements: retry-idempotent GitLab posting, thread resolve/unresolve,
   choosing among multiple own comments in a thread, richer Tangled support if
   its CLI/API exposes inline/threaded comments.
4. Tree-sitter syntax highlighting and structural movement (reuse the anchor
   parse layer), side-by-side diff polish.
5. File picker through the existing `Picker`/`open_picker`/`paint_picker`;
   collapsible files/hunks; review-progress sidebar with hunk/file reviewed
   marks; sticky file context in header; read-only LSP last.

Do not widen `package.blood` dependencies without checking `package.lock`;
the config parser is a deliberate TOML subset until settings grow.
