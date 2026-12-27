# bldiff handoff — next task: manual re-anchoring for stale comments

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.25** via flake + `package.lock`). The repo is at
`/Users/tommy/Projects/bldiff` on `main`, HEAD is the semantic-anchors commit
(immediately after `7db89b1 docs: refresh status and hand off semantic anchors`;
working tree clean, not pushed; tag `v0.2.1` predates the forge/thread/skill
and semantic-anchor work; `package.blood` version is still `0.2.1`).

Read `README.org` first, then `DESIGN.org` — especially §4 (comment anchors:
B quote + C semantic implemented), §8 (TUI), §9 (roadmap/next task), §11
(schema evolution/open questions), §12 (status/gaps), §14 (config).

## Current state

Repo layout (all Blood source at the package root):

- `model.blood` + `model_tests.blood` — `Kind` (`Todo`, `Question`, `Comment`),
  `Side`, `SemanticAnchor`, `Comment` (now has optional additive
  `anchor: Option<SemanticAnchor> = .None` with `@std.Json(omit_empty: true)`),
  `StateData`, `Submission`, `render_markdown` (payload tags `[todo]`,
  `[question]`, `[comment]`). Old state/submission JSON without `anchor`
  decodes to `.None` and remains quote-only.
- `anchor.blood` + `anchor_tests.blood` — new semantic-anchor module:
  `Definition`, `FileContext` (old/new line snapshots + cached defs),
  `lang_for_path`, `build_file_context`, `capture_anchor_for`,
  `refresh_anchor`, `relocate_semantic`, `file_context_index`/`file_index`.
  Uses a small dependency-free structural scanner: brace/comment/string-
  cleaned definition ranges for TS/JS/JSX/MJS/CJS, Rust, Go, C/C++, Java,
  Kotlin, Swift, C#, PHP, Scala, Dart, Zig, Blood; indentation scanner for
  Python `def`/`class`. Unsupported extensions, top-level lines, unbalanced
  brace parse failures, and ranges crossing the enclosing node produce no
  anchor.
- `repo.blood` + `repo_tests.blood` — `Review` has `contexts: Vec<FileContext> = []`
  (new field defaulted so old test literals still compile); `Assembler` builds
  a context once per changed supported file; `reload`/`load_review` cache them.
  `relocate(rv, c)` keeps its exact signature: tries `relocate_semantic`
  (same kind+name def nearest old node start on the matching side, offsets
  clamped to new node range, mapped start line must be a diff row) then falls
  back to `relocate_quote` (old quote scan). Returns `(row, start_line, end_line)`.
  Old side uses old snapshot defs/rows; new side uses new snapshot.
- `store.blood` + `store_tests.blood` — `.git/bldiff/` state, submissions,
  per-consumer cursors, `.git/bldiff/forge`, `clear_state`, `seal_drafts`
  (skips stale ids; struct update preserves anchor).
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
- `skill.blood` + `skill_tests.blood` — embedded markdown agent skill printed
  by `bldiff skill` (JSON field list now mentions optional `anchor`).
- `app.blood` + `app_tests.blood` — `Ui`, data-driven key dispatch, command
  palette, keybind list, search, comment drafts/editing/deleting, stale
  comments, semantic anchor capture on new/edit comments, anchor refresh in
  `relocate_all` (also fills anchors for old quote-only comments that now
  parse), collapse/reply/edit threads, PR scopes/pickers, centering, wrapping,
  `build_lines`, `paint`.
- `main.blood` — CLI (`show`, `next`, `wait [--json]`, `submit
  [--gh|--glab|--tangled]`, `skill`, `--config`), TUI host loop and editor
  suspend/reopen.
- `example-config/bldiff.toml` — gruvsimple palette, `[ui] reply_indent = 4`,
  `[keys]` mirroring every default keybind.

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 52 tests, all pass
blood build -o bldiff
./bldiff --version   # 0.2.1
blood lint           # advisory warnings only
```

## Key decision from the semantic-anchors task

Blood 0.0.25 `pkg/tree_sitter` is a pure-Blood runtime for **pre-extracted**
ABI 14/15 `.bstb` v2 tables. The pinned source under
`/private/var/folders/q3/p2wf0z757x16cjglgl1ccnlm0000gn/T/opencode/blood-v0.0.25/pkg/tree_sitter/`
ships **no language tables** and there is no grammar extractor in the repo;
`pkg/grammar` is the unrelated constrained-decoding engine (JSON Schema /
regex / EBNF), not a tree-sitter grammar compiler. So no dependencies were
added (`package.blood`/`package.lock` unchanged). `anchor.blood` implements
the same additive schema/relocation plumbing with a dependency-free structural
scanner. The schema is parser-agnostic; swapping extraction to tree-sitter
tables later should not change JSON or callers. Full details in DESIGN §4 C.

Useful facts:

- Tests are headless; there is **no pty** in the agent sandbox. UI tests drive
  `Ui` and `on_key`; forge tests cover pure argv/JSON parsers and fake CLI
  flows; real forge auth/network is not available here.
- Blood traps: no `let mut`, `str` has no `+`, functions declare
  `needs { service }` / `fails { error }` for everything they call/raise,
  pattern binds can't be `mut`, moving out of a mut parameter field must be
  put back on every exit path, `mut x: T` method receivers, `.Some` often
  needs an expected type. Load the Blood skill; `blood guide` / `blood show
  --docs` help.
- Priv helper names share the whole package namespace across files (a
  duplicate priv fn across two test files is a `duplicate_definition` error).
- `blood lint` has advisory warnings (silent catches, needless clones, unused
  `needs`); not errors.

## Next task: manual re-anchoring for stale comments

Goal (DESIGN §9 Next, §11 open stale-comments note, §12 gaps): let the user
re-anchor a selected stale draft/comment from the TUI to the current diff row
or range, instead of deleting and recreating it.

Current stale behavior:

- `relocate_all` in `app.blood` sets `ui.comment_rows[i] = NO_ROW` when
  `relocate(ui.review, c)` returns `.None`. Stale comments are rendered in a
  bottom `stale comments` section, are selectable (`cursor_comment` can point
  at them), stale drafts can be edited (`Enter`) or deleted (`x`), and `s`
  skips them (`stale_ids` passed to `seal_drafts`). Sealed comments are
  immutable; stale sealed comments stay visible but cannot be edited.
- `Comment` fields to update on re-anchor: `file`, `side`, `start_line`,
  `end_line`, `quote` (raw new anchored line texts without diff prefix),
  `anchor` (capture via `capture_anchor_for` from the current review for the
  new line/range; can be `.None` for unsupported/top-level), keep `id`,
  `kind`, `body`, `sealed` and `sealed` policy.
- Need a keybinding/command (e.g. `reanchor` on a key such as `A` or in a
  small prompt — check existing `keys.blood` registry + default keymap +
  `example-config/bldiff.toml` mirror test; adding a default binding requires
  updating the example config or tests fail). Scroll/select a live diff row
  or range (maybe reuse `visual`/range select) then confirm; status message on
  success/failure; should refuse on sealed comments or clarify policy.
- Decide and document: does re-anchoring work for stale drafts only (matches
  "sealed comments immutable" and `s` skips stale drafts) or also sealed
  metadata? Recommendation: stale drafts only; document if sealed stays
  immutable. Update `comment_rows`, persist state, update status, refresh
  anchor via `capture_anchor_for`, maybe clear stale display immediately.
- Tests: headless in `app_tests.blood` (construct stale state + review, select
  stale, trigger re-anchor to a live row/range, assert file/side/lines/quote/
  anchor updated, `comment_rows` live, persisted; sealed refusal; escape/cancel
  path; multi-file/old-side if supported). Keep stale comment tests and
  `seal_drafts` stale-id behavior green.

## Backlog after manual re-anchoring

In rough priority order (details in DESIGN §9, §11, §12, §13):

1. Tune `bldiff skill` / markdown wording with real harnesses; concrete
   opencode slash-command example.
2. Forge refinements: retry-idempotent GitLab posting, thread resolve/unresolve,
   choosing among multiple own comments in a thread, richer Tangled support if
   its CLI/API exposes inline/threaded comments.
3. Tree-sitter syntax highlighting and structural movement (reuse the anchor
   parse layer if grammar tables become available; currently no `.bstb`
   tables in Blood 0.0.25), side-by-side diff polish.
4. File picker through the existing `Picker`/`open_picker`/`paint_picker`;
   collapsible files/hunks; review-progress sidebar with hunk/file reviewed
   marks; sticky file context in header; read-only LSP last.

Do not widen `package.blood` dependencies without checking `package.lock`;
the config parser is a deliberate TOML subset until settings grow. If adding
tree-sitter later, verify whether Blood version/package tooling can provide or
extract `.bstb` tables before touching deps.
