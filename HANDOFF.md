# bldiff handoff — next task: manual re-anchoring for stale comments

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.25** via flake + `package.lock`). The repo is at
`/Users/tommy/Projects/bldiff` on `main`, HEAD includes the tree-sitter grammar
plugin work plus background grammar progress jobs (not pushed; tag `v0.2.1`
predates forge/thread/skill/semantic-anchor/grammar work; `package.blood`
version is still `0.2.1`). Leave pre-existing user edits uncommitted:
`app.blood` `// heyho`, `main.blood` extra blank lines in `usage`/
`grammar_usage`, and `example-config/bldiff.toml` `auto_install = ["blood"]`.

Read `README.org` first, then `DESIGN.org` — especially §4 (comment anchors:
quotes + C semantic anchors + tree-sitter grammar plugins), §8 (TUI), §9
(roadmap/next task), §11 (schema/open questions), §12 (status/gaps), §14
(config).

## Current state

Repo layout (all Blood source at package root; C under `ffi/` + `vendor/`):

- `model.blood` + `model_tests.blood` — `Kind` (`Todo`, `Question`, `Comment`),
  `Side`, `SemanticAnchor`, `Comment` (additive optional
  `anchor: Option<SemanticAnchor> = .None` with `@std.Json(omit_empty: true)`),
  `StateData`, `Submission`, `render_markdown`.
- `anchor.blood` + `anchor_tests.blood` — pure semantic-anchor module:
  `Definition`, `FileContext` (old/new snapshots + cached defs), heuristic
  structural scanner, `capture_anchor_for`, `refresh_anchor`,
  `relocate_semantic`. `lang_for_path` now returns the lowercase extension key
  for any extension (`txt`, `mini`, ...); heuristic scanning only runs for its
  supported brace languages + Python, while plugins can map any extension.
- `ts_plugin.blood` — tree-sitter bridge Blood FFI (`TsPluginSys` extern service
  over `ffi/ts_shim.c`), compact node blob decode (`TsNode`), normalized
  `extract_definitions` (function/class/struct/etc + name fields, JS/TS arrow
  `variable_declarator`, C declarator fallback), `merge_defs`.
- `grammar.blood` + `grammar_tests.blood` — grammar cache/manifest:
  `grammar_cache_root` (`$BLDIFF_GRAMMAR_DIR` → `$XDG_DATA_HOME/bldiff/grammars`
  → `~/.local/share/bldiff/grammars`), `load_manifest` (`tree-sitter.json`
  with nullable `file-types` + legacy `package.json` `tree-sitter`/name
  fallback, skips `content-regex` and type-less entries, normalizes file-types
  lowercase/no leading dot, extensionless basename key for Makefile/.bashrc),
  `installed_grammars`,
  `enrich_review_grammars` (parses old/new snapshots with matching plugin and
  merges defs into `FileContext`), `GrammarSettings`/`GrammarTools`/
  `GrammarSourceConfig`, `grammar_install_dir_tools`, `grammar_install_named_tools`
  (pinned known table with file-type hints: typescript=`v0.23.2` → builds
  typescript + tsx; javascript=`v0.23.1`; python=`v0.23.6`; rust=`v0.23.2`;
  go=`v0.23.4`; c=`v0.24.1`; cpp=`v0.23.4`; blood=`main`; yaml=`v0.7.2`;
  toml=`v0.7.0`; json=`v0.24.8`; jsonc=`v0.3.0` (GitLab WhyNotHugo);
  makefile=`v1.1.1` (grammar make); html=`v0.23.2`;
  css=`v0.25.0`; markdown=`v0.5.4`; org=`v1.3.2`; bash=`v0.25.1`;
  zsh=`master`; fish=`3.7.0`; lua=`v0.5.0`), `grammar_install_source_tools`
  (repo URL or local path + inner path/ref), `grammar_install_with`
  (config override aware), `auto_install_grammars`,
  `configured_grammar_for_ext`/`missing_grammar_for_paths` (prompt selection),
  `grammar_update`/`update_one` (rebuild installed grammars from config/builtin/
  recorded meta). `GrammarMeta` gained additive `origin_kind`, `origin_name`,
  `repo`, `path`, `ref_name` fields (old meta.json still decodes).
  `grammar_remove`, `grammar_run_cmd`/`grammar_git_cmd`/`grammar_cc_cmd`/
  `grammar_cxx_cmd`/`default_cc`/`command_available`.
- `ffi/ts_shim.c` — C bridge compiled into bldiff: `dlopen`s a grammar plugin,
  resolves `tree_sitter_<name>()`, uses vendored tree-sitter runtime to parse,
  emits compact `"BTS1"` node blob (40-byte records + string pool) + error
  handle; Blood reads/copies/frees via scalar/copy FFI calls (no `@indirect`,
  no `std.Unsafe`). Plugin load/parse errors are returned as data, never traps.
- `vendor/tree-sitter/` — vendored tree-sitter **v0.27.1** C runtime
  (`lib/src/lib.c`, `lib/include/tree_sitter/api.h`, unicode/wasm support
  files) + MIT/ICU licenses. Compiled into bldiff via `package.blood`'s
  `Ffi.common.Link` (`c_sources`, `include_dirs`, `c_flags: ["-std=c11"]`).
- `tests/fixtures/mini-grammar/` — committed tiny tree-sitter grammar
  (`grammar.js`, `tree-sitter.json`, generated `src/parser.c`, headers) used by
  `grammar_tests.blood` to compile a real plugin offline; no tree-sitter CLI
  needed for tests.
- `repo.blood` + `repo_tests.blood` — `Review` has `contexts: Vec<FileContext>
  = []`; `Assembler` builds contexts for every non-binary changed file with an
  extension (heuristic defs for supported extensions only); `load_review` needs
  `{ std.sys.Fs, std.sys.Env, TsPluginSys }`; `load_review_with(root, scope,
  use_tree_sitter)` controls enrichment, wrapper `load_review` defaults true,
  and `relocate` still tries semantic then quote and keeps its
  `(row, start, end)` API.
- `store.blood` + `store_tests.blood` — `.git/bldiff/` state, submissions,
  cursors, forge choice, `clear_state`, `seal_drafts`.
- `ipc.blood` — per-repo Unix socket (`show`, `next`, `ping`).
- `config.blood` + `config_tests.blood` — TOML-subset config: `[colors]`,
  `[keys]`, `[ui]`, `[treesitter]` (`enabled` default true, `auto_install`,
  `auto_update` default `[]` off / `"all_installed"` / list,
  `ask_install` default false, `git`/`cc`/`cxx` paths), and
  `[grammars.<name>]` (`source` repo URL/local path, `path`, `ref`, `types`).
  `parse_grammar_settings` + `grammar_section_names`; example-config drift
  test covers all builtin grammar names.
- `keys.blood` + `keys_tests.blood` — command registry/default keymap/parser.
- `input.blood` + `input_tests.blood` — readline layer + kill ring.
- `editor.blood` + `editor_tests.blood` — `$EDITOR` helpers/temp file.
- `forge.blood` + `forge_tests.blood` — GitHub/GitLab/Tangled submission sinks,
  PR scopes/threads/reply/edit.
- `skill.blood` + `skill_tests.blood` — `bldiff skill` markdown.
- `app.blood` + `app_tests.blood` — `Ui` (has `grammar: GrammarSettings`,
  `grammar_prompts`, `grammar_job: Option<GrammarJob>`, `grammar_busy`,
  `grammar_frame` defaults), key dispatch, palette/pickers, drafts/stale
  comments, semantic anchor capture/refresh. `open(..., grammar = default,
  defer_auto = false)` runs configured `auto_update` then `auto_install` once
  before reload when not deferred; `run_tui` passes `defer_auto = true` so
  startup auto becomes a queued `GrammarJob { action: "auto" }` with busy
  status before reload (suppressing `ask_install` while busy). `reload` uses
  `load_review_with(..., ui.grammar.enabled)` and calls `maybe_ask_grammar`
  (yes/no `PickKind.GrammarInstall` prompt; skip recorded in
  `grammar_prompts`). `start_grammar_job` queues install/update/update_all
  work (`grammar_job`, `grammar_busy`, `grammar_frame`) and refuses overlap.
  Command palette has unbound `install_grammar` (`Install grammar`) opening
  `PickKind.GrammarCatalog` with all known upstreams and cursor file's
  language first; `update_grammar` opens `PickKind.GrammarUpdateCatalog`
  (installed grammars, current file first); `update_all_grammars` checks for
  installed grammars and queues an update-all job. Picker selections queue
  jobs rather than blocking; `finish_grammar_job` clears busy, reloads on
  success, and sets status from child output/errors. `grammar_spinner_char`
  (10-frame Braille) / `grammar_busy_status` drive footer feedback;
  `run_grammar_job_sync` is the headless/test executor. `open`, `reload`,
  `on_key`, dispatch helpers and pickers need `{ std.sys.Fs, std.sys.Env,
  TsPluginSys }` (open also `std.sys.Process`); tests provide these plus
  `SystemEnv` where they call roots. `relocate_all` refreshes/fills anchors;
  stale rows are `NO_ROW`.
- `main.blood` — CLI (`show`, `next`, `wait [--json]`, `submit
  [--gh|--glab|--tangled]`, `skill`, `grammar install|update|list|remove|doctor`
  plus internal `grammar auto`, `--config`), TUI host loop. `main()` provides
  `TsPluginSys`; `run_tui` needs it and passes `loaded.grammar` to
  `open(..., true)`. `--config` is also forwarded to `run_cli`/grammar
  settings and to spawned grammar children. The TUI drains
  `take_grammar_job(mut ui)` into a background self-child
  (`spawn_grammar_child`: `grammar install|update|update|auto` with captured
  stdout/stderr), polls via `wait_within(0)` each loop while repainting the
  spinner, finishes via `finish_grammar_job`, and aborts an active child on
  exit. `grammar` commands load config (forced, else repo root or cwd) and use
  configured tools/sources; `doctor` shows resolved configured git/compiler
  paths. `grammar` commands work outside a git repo and never need the TUI.
- `example-config/bldiff.toml` — palette + reply_indent + `[treesitter]`
  defaults + all builtin `[grammars.<name>]` sources + full default keymap.

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 67 tests, all pass
blood build -o bldiff
./bldiff --version   # 0.2.1
blood lint           # advisory warnings only
```

Grammar plugin manual checks (with temp cache, no changes to real home):

```sh
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar install tests/fixtures/mini-grammar
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar update
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar update mini
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar list
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar doctor
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar remove mini
# Known names need git + cc, e.g. python/typescript/blood (network):
BLDIFF_GRAMMAR_DIR=/tmp/bldiff-grammars ./bldiff grammar install python
# Config overrides (example-config lists all builtins with source/path/ref):
# [treesitter] enabled=true ask_install=false auto_install=["mini"]
# git="", cc="", cxx=""
# [grammars.mini] source="path/to/grammar-or-repo", path="subdir", ref="tag"
```

Known behavior / constraints:

- Runtime fallback is graceful: no cache root, missing/corrupt plugin, wrong
  symbol, unsupported ABI, parse error (`root.has_error`), or unmatched
  extension all keep built-in heuristic definitions and quote relocation.
  CLI install failures return readable errors; `grammar doctor` reports missing
  `cc`/`git`/plugin files.
- Known grammar repos ship generated `src/parser.c` + `src/tree_sitter/parser.h`;
  no tree-sitter CLI is invoked. Source-only local dirs need `tree-sitter
  generate` run by the user first. `tree-sitter.json` entries with
  `content-regex` or no file-types are skipped (TypeScript's `flow`, markdown's
  `markdown_inline`). zsh/fish/org use legacy `package.json` metadata (fish's
  `tree-sitter` array; zsh/org inferred from `name`). Local grammar names must
  be `[A-Za-z0-9_-]+`; symbol is `tree_sitter_<sanitized>`.
- Grammar plugins are native code (`dlopen` in-process from trusted cache);
  install is explicit, never auto-fetched on file open. Documented in README
  and DESIGN §4/§11/§12. `package.blood`/`package.lock` deps are unchanged
  (`tui`, `fuzzy`, `git`); `pkg/tree_sitter`/`pkg/grammar` are still not used.
- Test suite compiles the fixture plugin with the host C compiler (`cc`/`$CC`);
  tests also exercise manifest legacy/null file-types normalization, missing
  source, missing `parser.c`, invalid C compile failure, missing/corrupt plugin
  fallback, unknown grammar names, and the known registry/aliases. Grammar
  progress tests cover queued catalog/update and ask-install jobs, spinner
  status changes, sync install/update completion, and deferred startup auto
  with ask-prompt suppression.
- Background grammar progress needs a real TTY to exercise end-to-end; tests
  cover queueing/spinner/headless execution and CLI `grammar auto` was checked
  directly. The child invocation relies on `std.sys.Process.self_path()`, so
  installed/symlinked `bldiff` binaries must resolve to the bldiff executable.
- Manual verification during implementation: installed/parsed Python,
  TypeScript (TS + TSX), C, Blood, C++, YAML, TOML, Makefile, HTML, CSS,
  Markdown, Org, Bash, Zsh, Fish, and Lua grammars with real temp cache;
  C returned a false `int` name before the declarator/type fallback was fixed,
  Python's `module` root was excluded from namespace definitions. Code
  grammars (cpp/bash/zsh/fish/lua) produced function/class defs; config/markup
  parsed cleanly but currently yield no definitions (quote-only anchors).

## Next task: manual re-anchoring for stale comments

Goal (DESIGN §9 Next, §11 open stale-comments note, §12 gaps): let the user
re-anchor a selected stale draft from the TUI to the current diff row or range
instead of delete + recreate.

Current stale behavior:

- `relocate_all` sets `ui.comment_rows[i] = NO_ROW` when `relocate` returns
  `.None`; stale comments render in bottom `stale comments` section, selectable
  via `cursor_comment`; stale drafts can be edited (`Enter`) / deleted (`x`);
  `s` skips them via `stale_ids` to `seal_drafts`; sealed stale comments stay
  immutable.
- To re-anchor: take a selected stale draft, then a live diff row/range (can
  reuse `visual` range select or add a "press key on stale then pick live
  row/range" flow); update `Comment` fields `file`, `side`, `start_line`,
  `end_line`, `quote` (raw anchored line texts without diff prefix), `anchor`
  via `capture_anchor_for` for current review (may be `.None`), keep `id`,
  `kind`, `body`, `sealed` policy. Update `comment_rows`, persist, set status.
- Decide/document key binding and sealed policy. Recommendation: stale drafts
  only; sealed comments remain immutable unless a deliberate decision changes
  it. Add command/key to `keys.blood` registry + default keymap AND
  `example-config/bldiff.toml` (tests enforce mirror); update README/DESIGN.
- Tests headless in `app_tests.blood`: stale state + review, select stale,
  re-anchor to live row and to range, assert file/side/lines/quote/anchor
  updated + `comment_rows` live + persisted; cancel/Esc path; sealed refusal;
  old-side/multi-file if supported. Keep stale send-skip tests green.
- Note new `on_key` / app helper roots need `SystemEnv` + `TsPluginSys` in test
  `provide` blocks; new helpers must declare `needs` if they call app roots
  (which pull `std.sys.Fs`, `std.sys.Env`, `TsPluginSys`).

## Backlog after manual re-anchoring

In rough priority order (details in DESIGN §9, §11, §12, §13):

1. Tune `bldiff skill` / markdown wording with real harnesses; concrete
   opencode slash-command example.
2. Forge refinements: retry-idempotent GitLab posting, thread resolve/unresolve,
   choosing among multiple own comments in a thread, richer Tangled support if
   its CLI/API exposes inline/threaded comments.
3. Grammar follow-ups: optional auto `tree-sitter generate` fallback for
   source-only dirs, prebuilt plugin downloads/registry, C++ scanner testing,
   more built-in known grammars/tags, plugin cache/ABI checks, avoid repeated
   `dlopen` per snapshot (currently each parse dlopens/closes plugin; single
   threaded), and tree-sitter syntax highlighting/structural movement using the
   same bridge/node stream.
4. File picker through the existing `Picker`/`open_picker`/`paint_picker`;
   collapsible files/hunks; review-progress sidebar with hunk/file reviewed
   marks; sticky file context in header; read-only LSP last.

Do not widen `package.blood` dependencies without checking `package.lock`;
the config parser is a deliberate TOML subset until settings grow. If adding
`pkg/tree_sitter`/`pkg/grammar` later, verify Blood 0.0.25 package/lock
availability and whether the native plugin path still covers the need first.
