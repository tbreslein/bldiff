# bldiff handoff — approved next task: PR discussions + sync controls

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.25** via flake + `package.lock`). The repo is at
`/Users/tommy/Projects/bldiff` on `main`. HEAD includes tree-sitter grammar
plugins/background grammar jobs, manual stale-draft re-anchoring, semantic
anchors, scoped/PR sessions restored across restarts, the master-stack forge
submit widget with background preflight/posting, forge/origin header
indicator + `Switch forge`, and only-PR-comment forge posting. Local commits
are not pushed; tag `v0.2.1` predates this work; `package.blood` version is
still `0.2.1`.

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
  `GrammarSourceConfig` (tool overrides include `git`, `tree_sitter`, `cc`,
  `cxx`; `tree_sitter` CLI auto-generates source-only grammar directories in a
  temp copy when `grammar.js` exists and parser files are missing),
  `grammar_install_dir_tools`, `grammar_install_named_tools`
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
  resolves `tree_sitter_<name>()`, caches loaded handles by path/symbol +
  file mtime/size stamp (invalidates and reloads changed plugins), uses
  vendored tree-sitter runtime to parse, emits compact `"BTS1"` node blob
  (40-byte records + string pool) + error handle; Blood reads/copies/frees via
  scalar/copy FFI calls (no `@indirect`, no `std.Unsafe`). Plugin load/parse
  errors are returned as data, never traps.
- `vendor/tree-sitter/` — vendored tree-sitter **v0.27.1** C runtime
  (`lib/src/lib.c`, `lib/include/tree_sitter/api.h`, unicode/wasm support
  files) + MIT/ICU licenses. Compiled into bldiff via `package.blood`'s
  `Ffi.common.Link` (`c_sources`, `include_dirs`, `c_flags: ["-std=c11"]`).
- `tests/fixtures/mini-grammar/` — committed tiny tree-sitter grammar
  (`grammar.js`, `tree-sitter.json`, generated `src/parser.c`, headers) used by
  `grammar_tests.blood` to compile a real plugin offline; no tree-sitter CLI
  needed for tests.
- `tests/fixtures/mini-cpp-grammar/` — tiny tree-sitter grammar with an
  external C++ `src/scanner.cpp` (generated `src/parser.c`/headers committed)
  used to test C/C++ separate compilation, linking, and scanner participation;
  install compiles parser.c as C and scanner.cpp as C++ before linking.
- `repo.blood` + `repo_tests.blood` — `Review` has `contexts: Vec<FileContext>
  = []`; `Assembler` builds contexts for every non-binary changed file with an
  extension (heuristic defs for supported extensions only); `load_review` needs
  `{ std.sys.Fs, std.sys.Env, TsPluginSys }`; `load_review_with(root, scope,
  use_tree_sitter)` controls enrichment, wrapper `load_review` defaults true,
  and `relocate` still tries semantic then quote and keeps its
  `(row, start, end)` API.
- `store.blood` + `store_tests.blood` — `.git/bldiff/` layout: default
  uncommitted state (`branches/<branch>.json`), per-scope/PR session state
  (`sessions/<branch>/<session>.json`), saved views (`views/<branch>.json`,
  `SavedView`), submissions, per-consumer cursors, forge choice, session-aware
  `load_state_key`/`save_state_key`/`clear_state_key`/`seal_drafts_key`, and
  `clear_all_state` (removes `.git/bldiff`; CLI=`bldiff clear`),
  `submission_consumed`, `retire_comment_in_submission`,
  `retire_pending_for_session`, `save_submission`, and session/branch-aware
  `next_pending_match` (skips retired submissions; legacy empty session still
  matches). Submissions carry `session`/`retired`; sealed comments carry
  `submission_id`; synced PR comments carry
  `remote_id`/`remote_thread`/`remote_author`/`remote_mine`. Legacy branch
  state is adopted by the first non-default session selected before a saved
  view exists.
- `ipc.blood` — per-repo Unix socket (`show`, `next`, `ping`).
- `config.blood` + `config_tests.blood` — TOML-subset config: `[colors]`,
  `[keys]`, `[ui]`, `[treesitter]` (`enabled` default true, `auto_install`,
  `auto_update` default `[]` off / `"all_installed"` / list,
  `ask_install` default false, `git`/`tree_sitter`/`cc`/`cxx` paths), and
  `[grammars.<name>]` (`source` repo URL/local path, `path`, `ref`, `types`).
  `parse_grammar_settings` + `grammar_section_names`; example-config drift
  test covers all builtin grammar names.
- `keys.blood` + `keys_tests.blood` — command registry/default keymap/parser.
- `input.blood` + `input_tests.blood` — readline layer + kill ring.
- `editor.blood` + `editor_tests.blood` — `$EDITOR` helpers/temp file.
- `forge.blood` + `forge_tests.blood` — GitHub/GitLab/Tangled submission sinks,
  PR scopes/threads/reply/edit, auth/file warnings, `filter_pr_comments`
  (only `Kind.Comment` goes to forges), changed-file filtering,
  `SubmitPlanPayload`/`build_submit_plan` (branch/session-filtered),
  `post_prepared_submission` / `post_submission`,
  `forge_flag`/`review_state_arg` for background child calls,
  `SyncPayload`/`reconcile_forge_threads` (root-comment import/mapping/update/
  deletion), and `delete_forge_argv`/`delete_forge_comment`.
- `skill.blood` + `skill_tests.blood` — `bldiff skill` markdown.
- `app.blood` + `app_tests.blood` — `Ui` (grammar job fields plus
  `forge_job: Option<ForgeJob>`, `forge_busy`, `forge_frame`,
  `submit_plan: Option<SubmitPlan>`, `forge_name`, `origin`), key dispatch,
  palette/pickers, drafts/stale comments, semantic anchor capture/refresh,
  session restore (`views`/session keys), shared `FloatWindow` chrome
  (full-border pickers + master-stack submit widget: Summary left, Review
  state radio top right, Review comment composer bottom right; Tab order
  Summary -> Review state -> Review comment; Ctrl-s confirm popup; Enter
  newline in composer; background forge jobs; `Switch forge`; `sync_pr`
  command reconciling fetched root PR comments into the active session;
  `x` deletes own synced comments on the forge and retires unposted submission
  copies for local sealed comments; `C C` retires pending session submissions). `open(..., grammar = default,
  defer_auto = false)` runs configured `auto_update` then `auto_install` once
  before reload when not deferred; `run_tui` passes `defer_auto = true` so
  startup auto becomes a queued `GrammarJob { action: "auto" }` with busy
  status before reload (suppressing `ask_install` while busy). `reload` uses
  `load_review_with(..., ui.grammar.enabled)` and calls `maybe_ask_grammar`
  (yes/no `PickKind.GrammarInstall` prompt; skip recorded in
  `grammar_prompts`). `A` (`reanchor_stale`) starts manual stale-draft
  re-anchoring: select a stale draft, `A`, move to a live row/range (`v`),
  `Enter` confirms (updates file/side/lines/quote/anchor, persists, clears
  stale status), `Esc` cancels; sealed/live comments are refused and unrelated
  commands are blocked while re-anchoring. `start_grammar_job` queues
  install/update/update_all work (`grammar_job`, `grammar_busy`,
  `grammar_frame`) and refuses overlap.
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
  [--gh|--glab|--tangled] [--state STATE] [--body TEXT]`, internal
  `submit-plan <forge>`, `skill`, `grammar install|update|list|remove|doctor`
  plus internal `grammar auto`, `submit-plan`, `sync-plan`, `--config`), TUI
  host loop with background grammar child and background forge child
  (`ForgeChild`: plan/send/sync). Internal `submit-plan`/`submit` accept
  branch/session selectors; manual `submit` resolves current branch + saved
  view session. `main()` provides
  `TsPluginSys`; `run_tui` needs it and passes `loaded.grammar` to
  `open(..., true)`. `--config` is also forwarded to `run_cli`/grammar
  settings and to spawned grammar children. The TUI drains
  `take_grammar_job(mut ui)` into a background self-child
  (`spawn_grammar_child`: `grammar install|update|update|auto` with captured
  stdout/stderr), polls via `wait_within(0)` each loop while repainting the
  spinner, finishes via `finish_grammar_job`, and aborts an active child on
  exit. `grammar` commands load config (forced, else repo root or cwd) and use
  configured tools/sources; `doctor` shows resolved configured
  git/tree-sitter/compiler paths. `grammar` commands work outside a git repo
  and never need the TUI.
- `example-config/bldiff.toml` — palette + reply_indent + `[treesitter]`
  defaults + all builtin `[grammars.<name>]` sources + full default keymap.

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 94 tests, all pass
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
  source-only local dirs with `grammar.js` auto-run `tree-sitter generate` in a
  temp copy when the CLI is available (`[treesitter] tree_sitter` or PATH);
  otherwise install reports the missing parser files and does not touch the
  source tree. Requested `tree-sitter.json` entries with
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
  with ask-prompt suppression. Re-anchoring tests cover row/range updates,
  persisted semantic anchors, cancel, blocked commands, and live/sealed
  refusal; grammar tests cover source-only auto-generation in a temp copy,
  C++ scanner fixture compile/parse (including configured CXX missing path),
  plugin cache invalidation on a changed/corrupt plugin file, alias config
  update/remove, nearest/gapped quote relocation, stale-anchor clearing,
  persist failure status, and IPC show/next selection resets.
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

## Completed recently

- Manual stale-draft re-anchoring (`A`/`reanchor_stale`, row/range capture with
  `selection_target`, persisted quote/anchor rewrite, cancel and sealed/live
  refusal; docs and tests updated).
- Grammar follow-up: source-only grammars with `grammar.js` auto-run
  `tree-sitter generate` in a temp copy via `[treesitter] tree_sitter`/PATH;
  plugin handles in `ffi/ts_shim.c` are cached by path/symbol + file stamp so
  repeated parses avoid `dlopen`/`dlclose` while changed plugin files reload;
  C++ scanner fixture/test covers separate C parser/C++ scanner compile and
  link (and caught clang++ rejecting parser.c when compiled as C++).
- Repo-wide review-fix pass (four reviewer angles): idle TUI redraw/rebuild
  eliminated with redraw gating + longer idle poll; page scrolling computes
  stops once; `work_signature` no longer clones Review; `BuiltPatch` reuses
  split lines and skips binary contexts; removed dead helpers/fields
  (`FilePatch` status/added/deleted, unused comment nav helpers, `Kind.marker`,
  `TsGrammarEntry.content_regex`, `extract_definitions` lang arg); unified
  config line parsing, known-name generation, startup auto sequence, alias
  grammar lookup, quote relocation (nearest match + gapped ranges), plugin
  cache nanosecond stamp, persist failure reporting, IPC selection resets,
  EOF-safe prompts, Tangled auth parsing, and run_wait cursor failure handling.
  Docs corrected for `ref` (tag/branch only), schema/config/scopes drift.
- Second review-fix pass: typed `GrammarAction` enum; indexed comments/threads
  by row for `build_lines`/`all_stops`/`ordered_comments`; dirty signature no
  longer retriggers redraws every 500 ms; quote relocation allows edited
  interior ranges while keeping nearest-duplicate and gapped old-side matches;
  legacy meta update dedupe by name; multi-meta alias remove; cross-file ranges
  rejected; config quoted `=` keys parsed; clear-state and forced-config errors
  surfaced; `send` rebuilds comment rows; quoted/unquoted range tests and
  thread-relocation/id_text tests added.
- Third review-fix pass: `ffi/ts_shim.c` walks children with `TSTreeCursor`
  (linear child iteration) and skips materializing error-tree blobs; C ABI
  diagnostic reports the actual 13..15 range; quote relocation short-circuits
  exact candidates; IPC accepts poll with a bounded wait and nonblocking
  client; `wait` checks stdout writes before advancing its cursor; symlink
  worktree entries use link-target bytes via `lstat`/`read_link`; reload
  persists relocated comments/anchors; stale composer targets are rejected;
  `show` normalizes `./`/repo-absolute paths and clears re-anchor state;
  Python triple-quoted strings are cleaned from heuristic scans; thread
  entries are not cloned during line building; grammar section prefix parsing
  is centralized; docs corrected for types/prompt mapping and config roles.
- Fourth review-fix pass: repo-local bldiff.toml auto_install/auto_update are
  stripped from `load_config` so cloned repos cannot auto-compile/load native
  grammars on launch (explicit `--config`/user config still allows); failed
  scope reload no longer claims a PR loaded; review-meta prompts abort on EOF;
  malformed scalar keybind values are ignored; `grammar remove c++` accepts
  known aliases; Tangled auth parses JSON via cursor; open composer clears
  thread selection; branch docs and IPC socket tests added (80 tests).
- Range-highlight follow-up: selecting a live comment box or composing/editing
  a comment highlights its file/side/line range with `range_bg`, alongside
  the existing explicit visual-range highlight.
- In-TUI forge submission: `S` (`submit_pr`, configured forge or forge picker)
  plus unbound palette commands `submit_github`, `submit_gitlab`,
  `submit_tangled`; checks auth, resolves pending submission + current branch
  PR/MR, shows a scrollable summary of target/comments, then review-state
  picker and optional review-comment prompt (GitHub/GitLab) before posting
  through shared `post_submission` and advancing the forge cursor. Esc cancels
  any step. Forge refactor now returns errors instead of printing so TUI can
  show them in status.
- Composer scroll fix: `follow_cursor` tracks the composer's full wrapped
  range (or caret line if taller than the viewport), so boxes anchored on
  the bottom row / range end stay visible while typing multiline comments.
- Forge discard warnings: comments whose file is outside the PR/MR changed
  files (best-effort `gh pr view --json files` / `glab api .../diffs`) are
  filtered before summary/posting with warnings; remaining empty plain
  comment submissions skip the forge call but still advance the cursor.
- Scope sessions + restore: comments persist per scope/PR session
  (`sessions/<branch>/<session-key>.json`; default uncommitted remains
  `branches/<branch>.json`); last scope + PR metadata save to
  `views/<branch>.json` and restore on startup (PR header/status too), with
  legacy branch state adopted by the first non-default session while no view
  exists. `C C` clears only the active session.
- Unified review/submit UI + feedback: shared `FloatWindow` chrome (full
  border) now backs pickers and the master-stack submit widget (Summary left,
  Review state radio buttons top right, Review comment composer bottom right;
  Tab/Shift-Tab focus, Ctrl-s confirmation popup, Enter newline in comment,
  Ctrl-o editor). Forge preflight
  (`bldiff submit-plan`) and posting (`bldiff submit --state ... [--body]`)
  run as background bldiff children with footer spinners. Header shows
  `forge: ... · origin: ...`; command palette `Switch forge` persists/saves
  the choice. Upward range selection moves the cursor to the range bottom
  and anchors the composer there.
- Kind separation + deletions: only `[comment]` entries go to forges;
  `[todo]`/`[ask]` (payload `[question]`) stay agent-local with warnings.
  UI labels explain roles; sealed comments still reject edits but `x`
  removes them from the active state view (submission files immutable).
- Master-stack review window: Summary left full-height, Review state radio
  buttons top right, Review comment composer bottom right; Tab/Shift-Tab
  focus Summary -> Review state -> Review comment; Ctrl-s opens a small
  confirmation popup (Enter confirms, Esc back); Enter in comment inserts a
  newline; inactive panes use visible bold foreground (not muted).
- Submission retirement + PR sync: session/branch-filtered pending selection;
  deleting sealed comments rewrites/retires unposted submissions, `C C`
  retires unposted session submissions, consumed submissions stay immutable;
  `sync_pr`/background `sync-plan` reconciles root PR comments (import, remote
  id mapping, remote edits/deletions, pending copy retirement); own synced
  comment `x` deletes on forge. PR sync limits: replies remain threads,
  Tangled comments have no file/line positions, no polling. 94 tests pass.

## Performance follow-ups (noted, not blocking correctness)

- Grammar enrichment still materializes/decodes the full tree-sitter node
  stream (kind/field/text strings and a second C blob copy) per snapshot even
  though only definitions are needed; interning strings, emitting fewer
  nodes, or exposing a definition-only bridge path would cut memory/CPU.
- `build_lines` still allocates/flattens every diff row and wraps comments/
  threads for off-screen lines on each redraw, and a running grammar spinner
  forces a redraw every 100 ms; consider caching built lines or a visible-
  window/line cache while keeping spinner updates cheap.
- `Assembler.add_file` still deep-clones each `Row` when copying a patch into
  `Assembler.rows` (Blood's `for` loop borrows elements); a consuming vector
  move/append would remove the duplicate row strings.
- `run_wait` still re-enumerates/sorts all submission ids every 100 ms; a
  cached max-id or timestamp could make long-lived waits cheaper.

## Next task (approved design, not implemented): PR discussions + sync controls

The user approved this design; implement it before the hunk/copy features
below. Existing thread outline in DESIGN §8 must be preserved (author footer,
replies bulk-indented by `[ui] reply_indent` non-cumulatively, Enter collapse,
R reply, E edit own last comment). Related existing root-only sync lives in
`forge.blood` (`reconcile_forge_threads`, `SyncPayload`, `SyncJob`), `app.blood`
(`sync_pr`, `finish_forge_job` Sync), `config.blood`, `keys.blood`.

### 1. Sync controls

- Add default normal-mode key `Y` -> `sync_pr` (Sync PR comments). Lowercase
  `y` is reserved for the future clipboard copy command below. Mirror in
  `example-config/bldiff.toml`; command palette shows key.
- Add `[forge] sync_interval = 0` config (seconds; 0 default = periodic sync
  disabled). Parse non-negative integer; malformed/negative -> 0. Add parser,
  config tests, example config/docs. (Repo-local config is fine; unlike native
  grammars this is just network polling.)
- Auto-sync immediately after a PR scope is selected via the PR picker (after
  `finish_scope_with_pull` succeeds), and also once when restoring a saved PR
  scope on startup. Only PR scopes with a configured forge; no auto-sync for
  local scopes.
- Periodic auto-sync only when: PR scope active, forge configured,
  `sync_interval > 0`, no forge/grammar job running/queued, and no modal
  (picker/composer/search/submit widget/editor) open; defer until idle.
  Deadline measured from previous sync completion; manual `Y` resets timer.
  Skip status churn if periodic sync finds no changes; report errors.
  Reuse existing background `ForgeJobKind.Sync` child + footer spinner.
- Need a scheduler timestamp in Ui/main host loop; existing 500 ms loop tick is
  coarse enough for whole-second intervals, or wake at min(500ms, deadline).

### 2. Persisted discussions + replies (single source of truth)

- Additive `Comment.remote_replies: Vec<RemoteReply> = []` (default `[]`;
  reply fields `id`, `author`, `body`, `mine`) or equivalent persisted thread
  data. Extend sync reconciliation to update root + replies (new/edited/
  deleted replies), including reply author/mine metadata; legacy state decodes
  unchanged.
- Make persisted state the single source of truth for synced discussions from
  PRs; eliminate/replace the volatile `ui.forge_threads` parallel model (or
  make it a derived projection) so replies survive restart and do not drift.
  `R`/`E`/reply-fetch should operate from persisted comment/thread data.
- Keep root `Comment` mapping by `remote_id`/`remote_thread`; replies do not
  need to become local comments. Unanchored PR discussions go to a bottom
  `PR discussions` section (rename from `PR threads`), not stale comments.
- Existing deletion rules stay: own synced root `x` deletes remote; another
  author's synced root refused; remote deletions remove local synced data.

### 3. Comment/discussion visual states

- Agent notes (`[todo]`/`[ask]`): keep current local boxes/tags/colors; sealed
  agent notes remain muted grey.
- Local PR comments (kind `Comment`, no `remote_id`): yellow `comment` accent,
  `[PR comment]` tag; sealed-but-not-synced shows `[PR comment · pending]`.
- Synced PR discussions (`Comment` with `remote_id`): new distinct discussion
  box styling that pops out:
  - Add palette keys `discussion` (border/author accent; default ANSI cyan 6)
    and `discussion_bg` (default 256-color 236) to `Palette`, `default_palette`,
    `color_keys`, `example-config`, docs, tests. Keep selection using existing
    `comment_selected_bg`/`comment_selected_border` (or document if a dedicated
    selected token is added).
  - Root box header line shows author: `▌ @alice · PR discussion · N replies`
    with accent author; own comments show `@me (you)`; body wrapped below.
  - Replies rendered inside same discussion box as one bulk indented by
    `[ui] reply_indent` (default 4, non-cumulative), each with author footer
    `— @bob` and body; collapsed root footer `— @alice · N replies collapsed`.
  - `Enter` toggles collapse; `R` replies in place using the existing thread
    composer; `E` edits own last comment; selection selects whole box and range
    highlight still uses root file/side/range.
  - A local pending PR comment that syncs to a remote root switches from yellow
    pending box to discussion style with author.
- `T` keeps role as show/hide toggle for the remote discussion layer (synced
  roots+replies+unanchored discussions). Local agent notes / local PR comments
  always visible. After selecting/restoring a PR scope with sync, discussions
  should default visible unless user hid them with `T` in this session.
- Keep `[ui] reply_indent` behavior and existing thread interaction semantics.

### 4. Tests / verification

- Config parse/default tests for `[forge] sync_interval`; example config mirror;
  default keybind `Y` drift test.
- Scheduler tests: 0 disabled, interval triggers only in PR scope, no overlap,
  modal/busy defer, manual sync resets deadline; selection/restore auto-sync
  queues one job.
- Reconciliation tests for replies: add/edit/delete reply, root deletion, pending
  copy retirement, persistence round-trip/legacy decode.
- Rendering/key tests: three comment families, author header/(you), reply
  indentation/collapse/reply/edit, `T` visibility, range highlight/selection.
- Keep `blood check`, `blood test`, `blood build -o bldiff` green; update
  README/DESIGN/HANDOFF and example config.

## Recorded future ideas / bugs (after the next task)

- **Clipboard copy (`y`)**: after the PR/forge work is done, add lowercase `y`
  on a line or `v` range to copy the selected contents to the clipboard
  (cmd `copy_selection`? distinguish from uppercase `Y` sync). Preserve raw
  source lines vs diff prefix decision; use platform clipboard mechanism and
  report status; add to keymap/example config/help/docs/tests. Wait until PR
  discussion UI is done.
- **Range selection across hunks / hunk expansion**: bug — visual ranges can
  currently cross hunk boundaries (even include other hunks/headers);
  `selection_target` only checks same file, not same hunk. Ranges should stay
  within one hunk/contiguous body. Evaluate/fix when implementing hunk
  expansion: expand a hunk by N lines on either side, or fold/unfold lines
  between hunks; may need to decouple hunk navigation (`]h`/`[h`) from the
  traditional git diff hunk boundaries. Record design before implementing.
- **TUI clear-all-state command**: `bldiff clear` is CLI-only. Add palette
  command with confirmation and make a running TUI handle full `.git/bldiff`
  deletion gracefully (reset/reload comments, threads, submit/plan state, saved
  view/session state, forge/origin indicator; external clear while TUI runs).

## Remaining backlog after the next task

Rough priority (details in DESIGN §9, §11, §12, §13):

1. Tune `bldiff skill` / markdown wording with real harnesses; concrete
   opencode slash-command example.
2. Forge reliability refinements: retry-idempotent GitLab posting (midway
   failures can still duplicate draft notes), thread resolve/unresolve,
   choosing among multiple own comments in a thread, richer Tangled support if
   its CLI/API exposes inline/threaded comments.
3. Remaining grammar follow-ups: prebuilt plugin downloads/registry, more
   built-in known grammars/tags, and tree-sitter syntax highlighting/structural
   movement using the same bridge/node stream.
4. File picker through `Picker`/`open_picker`/`paint_picker`; collapsible
   files/hunks; hunk expansion (above); review-progress sidebar with hunk/file
   reviewed marks; sticky file context in header; read-only LSP last.

Do not widen `package.blood` dependencies without checking `package.lock`; the
config parser is a deliberate TOML subset until settings grow. If adding
`pkg/tree_sitter`/`pkg/grammar` later, verify Blood 0.0.25 package/lock
availability and whether the native plugin path still covers the need first.
