# bldiff handoff — review-progress sidebar implemented

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.28** via flake + `package.lock`). The repo is at
`/Users/tommy/Projects/bldiff` on `main`; latest work builds on `d64935a`
(check `git log -1`). It includes tree-sitter grammar plugins/background
grammar jobs, manual stale-draft re-anchoring, semantic anchors, scoped/PR
sessions restored across restarts, the master-stack forge submit widget with
background preflight/posting, forge/origin header indicator + `Switch forge`,
only-PR-comment forge posting, persisted PR discussions with replies + sync
controls (`Y`, auto-sync, `[forge] sync_interval`), hunk expansion / fold
markers / scoped visual ranges with persistent reload state and hidden fold
markers by default, and the review-progress sidebar with content-keyed hunk
review marks. Local commits are not pushed; tag `v0.2.1` predates this
work; `package.blood` version is still `0.2.1`.

Read `README.org` first, then `DESIGN.org` — especially §4 (comment anchors:
quotes + C semantic anchors + tree-sitter grammar plugins), §5 (sync /
discussions), §8 (TUI), §9 (roadmap), §11 (schema/open questions), §12
(status/gaps), §13 (hunk expansion details), §14 (config).

## Latest — read-only LSP

- New `lsp.blood`: `LspSettings` / `LspServerConfig` config models,
  `lsp_server_for_path` extension matching, identifier token extraction and
  UTF-16 column mapping, file-URI encoding/decoding, Content-Length framing
  (`lsp_frame` / `lsp_pop_frame`), JSON-RPC client (`initialize` →
  `initialized` → `textDocument/didOpen` → one `definition`/`hover` request,
  answering server requests such as `workspace/configuration`, then aborting
  the child), and definition/hover result parsing (Location, LocationLink,
  MarkupContent, MarkedString arrays).
- Config: `[lsp] enabled` + `[lsp.<language>]` with `command = [...]`,
  optional `language_id` (default lowercase table name) and `extensions`
  (default known grammar file types for that name, else the name). Example
  config includes commented python/rust examples.
- Keymap: configurable `[keys] leader = "Space"` with `<leader>` tokens in
  bindings; default leader bindings `<leader> <leader>` collapse, `<leader> f`
  file picker, `<leader> b` sidebar, `<leader> e` editor, `<leader> t/a/c`
  todo/ask/PR comment, `<leader> T` PR threads. Vim-native `g g`, `g d`, `z z`,
  `z a`, `h/l`, `w/b/e`, `f/F/t/T`, `;,` and `Home/End` are defaults;
  plain `a`/`c` are free. Example config and the user's gearflake config were
  updated.
- TUI: horizontal cursor on source rows (`Ui.cursor_col`/`cursor_goal_col`,
  cell highlighted in paint) with `h/l`/`Left/Right` char moves, `w/b/e` word
  motions (continuing across source-line breaks), `f/F/t/T` find/till with
  `;`/`,` repeat, `Home/End` line edges, and vertical column preservation;
  `g d` (`lsp_definition`) and `K`
  (`lsp_hover`) query the identifier under that cursor (no symbol picker). Queries run as background `bldiff lsp-query`
  child jobs (`Ui.lsp_job`/`lsp_busy`/`lsp_frame`) with a temp snapshot of the
  reviewed old/new side so commit/branch scopes and deleted-side lines send
  the right content. Hover opens a scrollable `LspPopup`; definition jumps to
  a visible diff row, opens `$EDITOR` when outside the diff, or opens
  `PickKind.LspDefinition` for multiple targets.
- Validation: full `blood test` (new keymap/motion tests included);
  `tests/lsp_smoke.py` fake LSP server checks framing/
  didOpen/positions/server-request replies/previews/no-config;
  `tests/pty_smoke.py` exercises horizontal cursor + K hover popup and D jump
  through the real tmux host loop. Read-only by design: no diagnostics/
  completion/rename/formatting or persistent server session; definition
  previews read worktree files.

## Previous — forge reliability

- GitLab retry idempotence: `submit_gitlab` writes a per-submission journal
  at `.git/bldiff/forge-attempts/glab-<id>.json` after each successful draft
  create (plus published/approved flags), validated against submission id /
  branch / head_short / comment count. Retries skip created drafts and
  finished publish/approve steps; `post_prepared_submission` clears the
  journal only after the forge cursor advances. Fake `glab` integration covers
  a second-comment create failure then retry (3 total creates, 1 publish).
- Thread resolve/unresolve: `Comment.remote_resolved` / `ForgeThread.resolved`;
  GitLab parses discussion/note `resolved`, GitHub `load_forge_threads`
  augments REST threads with GraphQL `reviewThreads` metadata (thread id +
  `isResolved`), reconcile persists the state and renders `· resolved`.
  `X`/`resolve_thread` queues `ForgeJobKind.SetResolved { resolved }`
  (`forge-resolve` child verb) and calls `set_forge_thread_resolved` (GitHub
  GraphQL mutations, GitLab PUT `resolved=true|false`); Tangled is
  capability-gated with a clear status.
- Own-comment picker: `E` opens `PickKind.ForgeEditTarget` when a thread has
  several own comments/replies (single own comment still opens directly);
  labels show author + excerpt and `ForgeAction.Edit` targets the chosen id.
- Tangled capability check (from `tangled` CLI help): `comment reply` is only
  for issues; PR comments cannot be threaded and have no resolve support.
  PR replies remain top-level combined comments and resolve is refused.
  Tests now 210 pass.

## Previous — grammar follow-ups

- More built-in known grammars/tags: added java, c_sharp, ruby, php, kotlin,
  scala, zig, hcl, dockerfile, nix, r, elixir, diff (with aliases); example
  config mirrors all 34 known grammar sources.
- Prebuilt plugin downloads/registry: `GrammarSourceConfig.prebuilt`/`prebuilt_sha256`
  (`[grammars.<name>] prebuilt`, `sha256`), `[treesitter] prebuilt_registry`
  (JSON `{grammars:[{name,symbol,file_types,url,sha256}]}`); `grammar install`
  checks config prebuilt then registry before git/compile, downloads http(s)
  via curl or copies local/file:// paths, verifies optional SHA-256 via
  std.crypto, records metadata for `grammar update` re-download, and refuses
  checksum mismatches. curl override: `$BLDIFF_CURL`.
- Grammar syntax spans + structural movement: tree-sitter shim `BTS2` records
  add start/end byte columns and leaf/anonymous-word flags; `extract_highlights`
  maps leaf comment/string/number/type/anonymous-keyword nodes to per-line
  syntax spans cached on `FileContext.old_syntax`/`new_syntax`; `build_lines`
  attaches byte spans to VLines and `paint_syntax_line` paints existing palette
  colors over diff rows (hazard rows/plain fallback keep normal rendering).
  `[ s`/`] s` (`prev_symbol`/`next_symbol`) jump between changed definitions
  using grammar-enriched defs when available (falling back to the scanner),
  preferring exact definition start rows and falling back to the first visible
  row in a definition range; symbol jumps are confined to the current hunk
  and wrap within it (file-header/stale rows report "move to a hunk to jump
  symbols"). Built-in lexical fallback highlighting covers common code
  languages without a grammar plugin, and `examples/syntax-demo.ts` demonstrates
  highlighting out of the box.
- Diff visuals: `[ui] diff_style = "background" | "gutter" | "foreground"`
  (default background; gutter colors only +/- prefix; foreground old text
  coloring) plus explicit `[ui] syntax_highlighting` toggle; foreground +
  requested syntax auto-disables syntax and appends a status warning
  (`Ui.config_warning`, re-appended on reload). Background uses muted
  `Palette.add_bg`/`del_bg` (256-color 22/52; example Gruvsimple further muted
  to `#222920`/`#2e2123`) with `fg` left to syntax colors. Top-aligned file
  jumps keep virtual space: `follow_cursor` clamps only to `total - 1`, and
  paint renders leftover body rows as muted `~` virtual lines even after
  cursor movement inside the viewport. Symbol jumps (`[ s`/`] s`) are confined
  to the current hunk and wrap within it. Tests now 206 pass.

## Previous — ref-aware auto-refresh, deferred sync completion, focusable sidebar

- Commit/branch scopes now auto-refresh on ref movement: `repo.revision_signature`
  resolves the scope's revision specs to OIDs, `scope_ref_signature` watches
  HEAD plus scope refs (LastCommit/HeadVsCommit/CommitVsCommit/HeadVsBranch/
  BranchVsBranch), and Staged watches index + HEAD; worktree edits still do
  not move commit/branch scopes (tests cover HEAD commits and branch moves).
- Sync completion under an open modal/composer no longer mutates the live
  view: `finish_forge_job` validates the payload and stores a `PendingSync`
  (`Ui.pending_sync`); `maybe_auto_refresh` applies it once idle by
  reconciling against the latest saved session state (so edits saved while
  the prompt was open are preserved), then updates UI/status and retires
  submission copies.
- Sidebar current-file vs focus styling: the diff-current file uses a `▌`
  gutter bar + bold review color, while the sidebar-focused row owns the
  full-row `comment_selected_bg` background (previously both used matching
  defaults `cursor_bg`/`comment_selected_bg`).
- Focusable review sidebar: `PaneFocus{Diff,Sidebar}` / `Ui.focus`,
  `sidebar_selected` path key, `sidebar_collapsed` folder paths; `Tab`
  (`toggle_focus`) focuses/returns, j/k/page/g/G move, Space toggles
  directory (or file) fold, Enter on dir toggles / on file jumps to its
  header at the top of the diff viewport and returns focus, `m`/`M` mark the selected file or directory
  subtree reviewed/unreviewed, Esc returns, diff-only commands are refused
  with a hint, and sidebar-scoped footer/help hints plus focused-row
  highlight/scroll are wired. Scope switches/clear-all reset focus and fold
  state. Tests now 199 pass.

## Previous — CI wiring, sticky file header, file picker

- CI (`.github/workflows/check.yml`) now runs `blood check`, `blood test`,
  builds `bldiff` and runs `tests/fake_forge_cli.py`, `tests/pty_smoke.py`,
  `tests/perf_smoke.py`, plus a `blood bench bench_tests.blood` smoke run;
  `flake.nix` devShell provides `python3` and `tmux`.
- Header row 0 remains the scope/PR title and row 1 is the left-aligned
  forge/origin indicator. Inside the diff viewport, when the top visible line
  belongs to a file whose `FileHeader` scrolled off, `sticky_file_text` paints
  that file's marked header as a pinned row at the top of the body and renders
  one fewer diff line (`diff_viewport_rows` keeps cursor follow/centering
  aligned); real visible headers suppress it.
- `f` (`file_picker`, also in the palette/help/example config) opens the shared
  floating picker over changed files in diff order, marks the current file and
  reviewed files, fuzzy filters, and jumps to the chosen `FileHeader` clearing
  visual range; allowed during stale-draft re-anchor. Default binding is
  `["file_picker"]`: `top_on_selection` scrolls the chosen header to the top
  of the diff viewport (chain steps after a picker are still deferred in
  `Ui.after_picker` for custom chains). Tests now 199 pass.
- Help picker now word-wraps header/detail rows across the actual window width
  (big up to 140 cols on wide terminals) with visual-row scrolling and
  scrollbar, fixing clipping on narrow terminals.

## Previous — discoverability, contextual footer, two-line header

- `keys.blood` `CommandInfo` now carries `group`, `description`, and `aliases`
  for every command, plus `command_info`, `primary_binding`, `sequence_label`,
  and `prefix_hints` helpers. `?` opens a searchable, task-grouped help picker
  with a context-first `Here` section (read-only; Enter/Esc close); the `:`
  palette is grouped by task, searches titles/ids/groups/aliases/descriptions/
  keys, and keeps session recents first. Pending multi-key prefixes show
  which-key continuations in the footer, and the normal footer shows live
  contextual hints resolved from the active keymap (diff/header/draft/range/
  PR scope/composer). Tests now 194 pass.
- TUI header is two lines: title/dirty status on row 0, forge/origin indicator
  on row 1; body starts at row 2 and `visible_rows` reserves three rows
  (two header + footer), so long titles cannot collide with the indicator.
- The old `Ui.help` boolean and long clipped help footer were removed.

## Previous — hunk-wide range movement + collapsed-comment summary box

- Visual `v` range movement is now bounded by the anchor hunk body rather than
  its side: starting on a `-` deletion row can move up/down across context,
  deletions and additions (range selection still rejects crossing headers/folds
  and other files; selection_target uses the cursor-end row's side/quote).
- Comments hidden under a collapsed file/hunk are no longer rendered as
  comment boxes or included in navigation/search while folded. `build_lines`
  emits a comment-box-style `VClass.CollapseSummary` row immediately below the
  folded file/hunk header with dynamically counted hidden comments by kind
  (e.g. `hidden: 2x ask, 1x todo, 3x comments`), respecting `T` visibility;
  `hidden_comment_owner`/`hunk_hidden_contains` map comments to the collapsed
  owner (including expanded context ranges), and expanding restores the actual
  boxes/exact lines. A selected comment hidden by collapse has its selection
  cleared. Tests now 190 pass; added deterministic collapse/relocation and
  hunk-wide range property tests, pure `blood bench bench_tests.blood`
  benchmarks, and `tests/` scripts for fake forge CLI integration
  (`fake_forge_cli.py`), real tmux PTY host-loop smoke (`pty_smoke.py`), and
  local performance smoke (`perf_smoke.py`).

## Most recent completed work — auto-refresh, async forge jobs, collapsible files/hunks

Three agreed features landed together on `main` (not tagged):

- **Auto-refresh / auto-reload** (`repo.blood` + `app.blood` + `main.blood`):
  `repo.worktree_status_signature(root)` (bundled `pkg/git` status path+XY, no
  subprocess, "" on error) and `repo.load_review_with_signature(root, scope,
  use_tree_sitter)` (builds the same status signature from the entries already
  read for Uncommitted/Unstaged, "" otherwise) so new/untracked/renamed files
  are noticed. `reload` sets `ui.work_sig` from the scope-gated
  `base_drift_signature` — `work_signature` (file stats + index) for
  Uncommitted/Unstaged, index+HEAD for Staged, and revision OIDs for
  commit/branch scopes (worktree edits never move those diffs) — caches `ui.status_sig`/
  `status_sig_known`, and schedules the next status re-scan at `now + 2s` (`0`
  when `now_ns == 0` so tests still scan). `maybe_auto_refresh(mut ui)` runs on
  the 500 ms drift poll: editor active -> false; a pending PR-choice picker
  opens once no modal blocks it; always recomputes the cheap base signature,
  and re-scans the status signature for Uncommitted/Unstaged only when unknown,
  in a zero-time test, or past the 2 s throttle (base or status change =
  dirty); no drift -> false (unless a deferred `dirty` reload is now allowed);
  otherwise sets `dirty`/`work_sig`, reloads in place when idle, defers (dirty
  badge stays) while `auto_reload_allowed` is false (composer/visual
  range/reanchor/picker/submit-plan/search/editor/forge-busy/grammar-busy/
  pending key chord/clear-confirm), and clears `dirty` if reload fails to avoid
  a retry loop. On the first poll after startup (`status_next_ns == 0` with the
  clock running) the throttle is armed without re-walking status. Manual `r`
  still works.
- **Async remote actions** (shared `ForgeJob`/`spawn_forge_child` child pattern;
  `forge.blood` + `app.blood` + `main.blood`): `ForgeJobKind` gained
  `ListPrs(PrFilter)` / `ResolvePr` / `Delete`; `ForgeJob` gained
  `local_comment_id: u64 = 0`; `start_forge_job` gained a trailing
  `local_comment_id` default param + busy labels. `PrListResult` derives
  `std.Json`; `pr_filter_arg`/`parse_pr_filter` added. Internal CLI verbs
  `pr-list <--gh|--glab|--tangled> --filter <mine|review|any>`,
  `current-pr <--gh|--glab|--tangled>`, and
  `forge-delete <--gh|--glab|--tangled> --pr-id ID --comment-id ID` write JSON
  `PrListResult` / exit codes; `spawn_forge_child` passes their args. TUI:
  `start_pr_scope`/forge-picker `ForgePending.Prs(filter)` queue `ListPrs`
  (finish opens `PickKind.PullRequest` with the same labels, or "no pull
  requests found"/"could not load PRs: …"); `start_sync` with no `ui.pull`
  queues `ResolvePr` (finish sets `ui.pull` then `queue_sync_job`, or
  "no open <forge> for the current branch"/"sync failed: …");
  `delete_selected_draft` for an own synced comment queues `Delete` (local state
  untouched until finish; success removes by `local_comment_id`, adjusts
  `cursor_comment`, persists; failure keeps the comment + "delete failed: …").
  Local/sealed deletion stays synchronous; `open_pr_picker` removed.
- **Collapsible files/hunks** (`repo.blood` + `app.blood` + `keys.blood`):
  `DiffHunk.collapsed` / `FilePatch.collapsed` flags; `rebuild_review_rows`
  emits only the header for collapsed files/hunks and skips adjacent fold
  markers; `capture_collapsed_files`/`capture_collapsed_hunks`/
  `apply_collapsed_state` preserve state across reloads by path/content key;
  `relocate_quote` falls back to the file header row when no visible same-side
  row exists. `Ui.collapsed_files`/`collapsed_hunks`; `toggle_collapse` bound to
  `Space` (refuses while a visual range is active); `build_lines` prefixes
  headers with `▸`/`▾` combined with `✓`. Collapse state clears on scope switch
  and clear-all.

Validation: `blood check app.blood repo.blood keys.blood forge.blood main.blood`
passes (`ok: check`) and `blood build` succeeds in the networked checkout; the
full suite runs in the offline workspace (see below) at 187 tests, all pass.

Round-3 local fixes: synced PR-comment quotes fall back to the file snapshot
when visible rows are collapsed; `apply_collapsed_state` skips hunk-key work for
files whose path prefix matches no stored key; sync idles through the shared
`ui_modal_or_busy` predicate; base-drift and status scans enumerate every
`ScopeMode` arm explicitly; the status rescan is skipped when a base change or
dirty flag already reloads; collapse edge guards reject stale comments and
collapsed-hunk context edits and open the editor at a comment's true line; and
status/work signatures are length-prefixed.

Review-fix guards (also in this section's code, covered by tests): `ResolvePr`
finish re-checks branch/session/pull before applying so a background resolve
can't clobber a PR selected meanwhile; `ListPrs` finish re-checks
branch/session (not `ui.pull`) and cancels with "PR list cancelled — scope
changed" on mismatch; `Delete` finish matches both the local id and the remote
id so a reused local id is left untouched; the PR-choice picker defers when a
modal/busy flow is open and reopens once idle (one shared `ui_modal_or_busy`
predicate gates both the picker and auto-reload); a new PR list clears any
stale `pr_choices`/`pr_picker_pending` first. Auto-refresh now re-uses the
status signature captured during `load_review_with_signature` and re-scans it
at most every 2 s (cheap file/index stats every poll, scope-gated so
commit/branch scopes never reload on worktree mtimes), prunes collapsed
file/hunk state whose keys vanished on reload, and `u`/`U` skip hunks hidden
inside collapsed files via an O(1) per-file `collapsed` check. Collapsed-file
comment relocation keeps a hidden true line over a nearer visible duplicate
when the recorded line still holds in the snapshot.

## Most recent completed work — review-progress sidebar

- `repo.blood`: `DiffHunk.reviewed`, `FilePatch.staged`/`unstaged`/`reviewed`,
  `HunkReview`/`FileReview` records plus `file_reviewed`,
  `file_review_counts`, `mark_hunk_reviewed`, `mark_file_reviewed`,
  `capture_hunk_reviews`/`apply_hunk_reviews_retain` and
  `capture_file_reviews`/`apply_file_reviews_retain`. Hunk marks share the
  existing content-based `FilePatch.hunk_keys` identity with expansion
  requests (path + changed Add/Del rows + duplicate ordinal). Progress
  persists per branch/session in `.git/bldiff/progress/<branch>/<session>.json`
  (`ProgressData` in `store.blood`; loaded/pruned during `reload`, saved on
  every mark; corrupt/missing files fall back empty). `load_review_with`
  fills staged/unstaged flags from git status (Uncommitted scope records both
  flags, including files with staged+unstaged edits; Staged/Unstaged scopes
  mark their side; untracked counts unstaged; conflicts count both).
- `app.blood`: `Ui.sidebar_open` (default true), `Ui.hunk_reviews`,
  `Ui.file_reviews`; reload loads persisted progress (falling back to
  in-memory marks), reapplies surviving hunk/file records by content key and
  prunes edited records from disk; scope switches load the target session's
  marks and clear-all removes them. `sidebar_width`/
  `diff_pane_width` reserve a left pane (22–30 cells, hidden below 48 columns
  or when collapsed), `sidebar_rows` builds the progress title + directory/file
  tree (single-child dir chains collapsed, long names front/end-elided) with
  two-line file rows (basename; indented `○`/`◐`/`✓` + `done/total` +
  staged/unstaged badge, compressed to `S`/`U`/`S+U` when narrow),
  `paint_sidebar` colors files and folders regular fg / yellow (`comment`) /
  green (`add`) for unreviewed/partial/reviewed, paints with escaping and
  scrolls to keep the current file's two lines visible, and `build_lines`
  uses the narrower pane width and prefixes reviewed file/hunk headers with
  `✓`. Commands:
  `toggle_sidebar` (`b`), `mark_reviewed` (`m`: hunk toggle + advance to next
  unreviewed; file-header wholesale toggle), `mark_file_reviewed` (`M`:
  whole-file toggle from any row in the file), `next_unreviewed` (`u`) /
  `prev_unreviewed` (`U`); visual
  ranges refuse marking; zero-hunk/binary files use explicit file marks.
- `keys.blood` + `example-config/bldiff.toml`: registered the three commands
  and default keys `b`/`m`/`M`/`u`/`U`; example config mirrors them.
- README/DESIGN updated; tests now 157 pass (added model/UI/Grid/reload tests,
  plus staged/unstaged flags and clear-all review reset). Cover sheet:
  `HunkReview` keys match `HunkExpansion` keys across shifted reloads; edited
  hunk drops both and prunes disk; marks restore on a fresh TUI instance;
  auto file review and wholesale file toggle; range refusal; sidebar
  render/escape/toggle/narrow hide; scope switch loads target session;
  progress JSON roundtrip/corrupt fallback.

## Earlier completed work — relocation guard test + hunk expansion follow-ups

- Quote relocation: added visible multi-line regression coverage for the
  `quote[0] == last` / `end_line == start_line` (span 0) and positive-span
  duplicate-quote happy paths; no behavior change.
- Hunk expansion persists in-memory across `r` reloads: `repo.blood` derives
  and caches content keys per hunk in `FilePatch.hunk_keys` (path + ordered
  changed Add/Del rows + duplicate ordinal, no indices/line numbers),
  `capture_hunk_expansions` records stored `expand_above`/`expand_below`
  requests, and `apply_hunk_expansions_retain` reapplies them before
  relocation/rebuild and returns surviving records for `Ui.hunk_expansions`
  (clears on scope/PR switch and clear-all); unchanged hunks survive line
  shifts, edited/split/merged hunks collapse, newly appearing hunks start
  collapsed, `O` records all current hunk requests.
- Fold markers hidden by default: `[ui] show_fold_markers` config (bool,
  default `false`; malformed -> false) parsed in `config.blood`, wired through
  `main.blood` to `Ui.show_fold_markers`; `build_lines` skips emitting `VLine`s
  for `RowKind.Fold` unless true, while `Review.rows` projection and
  cursor/search/comment behavior remain unchanged. README/DESIGN/
  example-config updated; tests now 149 pass.
- TUI output escapes terminal hazards (`std.text.escape_term_hazards`) across
  headers, diff rows, comments/composer, footer/search, pickers, floating
  windows, submit widget text and cursor cells; Grid paint tests cover
  diff/header/footer and picker/helper escaping.

## Next steps

1. **Interactive smoke pass** in a real terminal (tests are headless/
   Grid-based; no pty host test exists): confirm fold markers hidden by
   default and `[ui] show_fold_markers = true` restores them; `+`/`-`/`O`
   and `m`/`u`/`U`/`b` work with markers hidden; sidebar staged/unstaged badges,
   progress, marking/advancing, file wholesale toggle, resize/narrow hide,
   and review mark + expansion persistence across `r` reloads; edited hunks
   reset; scope switch/clear-all clears; folded-line comments stay anchored;
   range/search/cursor navigation remains sound.
2. Remaining backlog below (skill wording, forge refinements, grammar
   follow-ups, file picker/sticky header/LSP).

The remaining backlog below is still open.

## Current state

Repo layout (all Blood source at package root; C under `ffi/` + `vendor/`):

- `model.blood` + `model_tests.blood` — `Kind` (`Todo`, `Question`, `Comment`),
  `Side`, `SemanticAnchor`, `RemoteReply` (`id`/`author`/`body`/`mine`),
  `Comment` (additive optional `anchor: Option<SemanticAnchor> = .None` with
  `@std.Json(omit_empty: true)`, plus synced PR metadata and persisted
  `remote_replies: Vec<RemoteReply> = []` / `remote_collapsed: bool = false`),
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
  vendored tree-sitter runtime to parse, emits compact `"BTS2"` node blob
  (48-byte records with columns + string pool) + error handle; Blood reads/copies/frees via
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
- `config.blood` + `config_tests.blood` — TOML-subset config: `[colors]`
  (including `discussion`/`discussion_bg`), `[keys]`, `[ui]`, `[forge]`
  (`sync_interval = 0` seconds; malformed/negative -> 0), `[treesitter]`
  (`enabled` default true, `auto_install`,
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
  `SyncPayload`/`reconcile_forge_threads` (root + reply import/mapping/update/
  deletion persisted into comments), and `delete_forge_argv`/
  `delete_forge_comment`.
- `skill.blood` + `skill_tests.blood` — `bldiff skill` markdown.
- `app.blood` + `app_tests.blood` — `Ui` (grammar job fields plus
  `forge_job: Option<ForgeJob>` with additive `periodic`, `forge_busy`,
  `forge_frame`, `submit_plan: Option<SubmitPlan>`, `forge_name`, `origin`,
  sync scheduler fields `sync_interval`/`now_ns`/`sync_last_ns`/
  `sync_timer_armed`/`sync_auto_pending`), key dispatch,
  palette/pickers, drafts/stale comments, semantic anchor capture/refresh,
  session restore (`views`/session keys), shared `FloatWindow` chrome
  (full-border pickers + master-stack submit widget: Summary left, Review
  state radio top right, Review comment composer bottom right; Tab order
  Summary -> Review state -> Review comment; Ctrl-s confirm popup; Enter
  newline in composer; background forge jobs; `Switch forge`; `Y`/`sync_pr`
  reconciling fetched PR roots + replies into persisted session state;
  `maybe_auto_sync_scope` on PR selection/restore; `maybe_periodic_sync`
  scheduler; `x` deletes own synced comments on the forge and retires unposted
  submission copies for local sealed comments; `C C` retires pending session
  submissions). Persisted synced comments are the sole discussion model
  (`forge_threads`/`thread_rows`/`cursor_thread` removed); `T` toggles the
  remote discussion layer, `R`/`E` use persisted comment/replies and rebuild a
  transient `ForgeThread` projection for forge CLI calls; comment families
  render agent notes, yellow local `[PR comment]`/`[PR comment · pending]`, and
  cyan-accent `discussion`/`discussion_bg` discussion boxes (author header
  `@author · PR discussion · N replies`, `(you)` for mine, bulk-indented reply
  bodies + `— @author` footers separated by a bar-only blank row, collapsed
  footer, unanchored bottom `PR discussions`). `R`/`E` queue background
  `ForgeJobKind.Reply`/`Edit` jobs (internal child verbs `forge-reply` /
  `forge-edit`) shown with the footer spinner; completion queues an immediate
  sync to reconcile persisted replies/edits. `open(..., grammar = default,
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
  (`ForgeChild`: plan/send/sync), config `sync_interval` applied to `Ui`, loop
  updates `ui.now_ns` and calls `maybe_periodic_sync`. Internal `submit-plan`/`submit` accept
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
- `example-config/bldiff.toml` — palette (incl. `discussion`/`discussion_bg`)
  + reply_indent + `[forge] sync_interval` + `[treesitter]` defaults + all
  builtin `[grammars.<name>]` sources + full default keymap (incl. `Y`).

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 149 tests, all pass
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
- PR discussion sync tests cover root + reply reconciliation (add/edit/delete,
  root deletion), pending submission retirement on remote deletion, persisted
  JSON round-trip and legacy decode, sync scheduler gating (interval 0, PR
  scope only, modal/busy defer, no overlap, periodic no-change status,
  manual reset), auto-sync once on PR selection/restore (none for local), and
  rendering/keys for all three comment families, authors/(you), collapse,
  reply/edit, `T` visibility, and range highlight. The hidden local notes
  stay visible across `T`; discussions default visible.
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
  comment `x` deletes on forge. (Replies became persisted discussions and
  polling/auto-sync landed in the follow-up below; Tangled still has no
  file/line positions.)

## Performance follow-ups (noted, not blocking correctness)

- Grammar enrichment still materializes/decodes the full tree-sitter node
  stream (kind/field/text strings and a second C blob copy) per snapshot even
  though only definitions are needed; interning strings, emitting fewer
  nodes, or exposing a definition-only bridge path would cut memory/CPU.
- `build_lines` still allocates/flattens every diff row and wraps comments/
  threads for off-screen lines on each redraw, and a running grammar spinner
  forces a redraw every 100 ms; consider caching built lines or a visible-
  window/line cache while keeping spinner updates cheap.
- `run_wait` still re-enumerates/sorts all submission ids every 100 ms; a
  cached max-id or timestamp could make long-lived waits cheaper.

## Completed: hunk expansion + cross-hunk range fix

- `FilePatch` retains full old/new line snapshots (including extensionless
  text files), canonical `DiffHunk` change blocks/baseline rows, header text,
  and binary flag; `Review.rows` is rebuilt by `rebuild_review_rows` as a
  projection adding expanded context and display-only `RowKind.Fold` markers
  (`⋯ N lines hidden — + expand · O all`). `load_review_with` projects once on
  load. Hunk headers recompute visible old/new start/count ranges.
- `+` / `-` expand/collapse the hunk containing the cursor by
  `HUNK_EXPAND_STEP` (10 lines per side, clamped at file/gap edges); `O`
  expands all hunks in the current file (top/between/bottom gaps assigned to
  the upper hunk, keeping headers). Fold markers are skipped by stops/cursor
  navigation; commands on file headers/stale/unanchored rows show a status.
  Cursor row/line and selected comment are preserved across row rebuilds via
  `RowCursor`/relocation. `clear-all-state` etc unaffected.
- `selection_target` now rejects visual ranges unless start/end are same
  file + same side and every row between is a contiguous visible source row
  (Ctx/Add/Del); crossing headers/fold markers is rejected. While a visual
  range is active, movement stops are restricted to source rows of the
  anchor hunk + side (page/g/G clamp; hunk/file jumps are rejected; comments
  can't be selected); `v` requires starting on a diff source row.
- Added repo projection/expand/collapse/expand-all tests and UI
  navigation/range/expand/range-constraint command tests. 120 tests pass.

## Completed: hunk-expansion review-fix round

- `rebuild_review_rows` is the single row producer: `Assembler` no longer
  builds a throwaway `rows` copy (the load path projects once, and
  `Assembler.rows` is gone); the `old_rows` clone and dead header-fallback
  branch are removed, and `hunk_header_text`/`hunk_allocations` are shared
  helpers so hunk-header formatting isn't duplicated.
- `expand_hunk`/`collapse_hunk`/`expand_all_hunks_file` now decide success from
  clamped effective context allocations (computed before any mutation), not
  from `rows.len()`. A 1-line hidden gap that swaps a `Fold` for a `Ctx` at
  equal row count, and shared-gap reallocation at equal row count, both return
  `true` with rows/hunks coherent; repeated expansion is a true no-op and a
  reverted state can no longer leave a stale projection.
- While a visual `v` range is active, `+`/`-`/`O` are rejected with a
  "finish range selection" status instead of mutating rows; `range_anchor`
  bounds-checks its anchor row.
- Cursor safety: collapsing context that hides the selected row moves the
  cursor to the owning hunk header (`hunk_header_row`), else the nearest
  non-`Fold` row; reload/restoration never strands the cursor on a `Fold`;
  search (`row_matches`) skips `Fold` markers.
- Folded-line comments no longer go stale: `relocate_quote` falls back to the
  file's full old/new snapshots and returns the nearest visible same-side row
  plus the true line numbers, so a comment on a collapsed context line stays
  selectable/sendable and re-expansion returns to the actual line.
- Perf: no whole-`FilePatch` deep clones per generated context row or per gap
  helper (`hunk_top_gap`/`hunk_bottom_gap`/`equal_line_text` take borrows),
  and row ranges are written in place rather than re-cloned.
- Tests: 129 pass (added 1-line gap, shared-gap reallocation, whole-file
  add/delete, folded-line comment relocation, visual-range expansion
  rejection, collapse-cursor fallback, search-fold exclusion, reload fold
  normalization).

## Completed: hunk-expansion fix round 2

- `Assembler.add_file` no longer goes through `build_patch`, so the load path
  never builds a throwaway flat `rows` projection: `diff_file` produces only
  hunks/snapshots/stats, and `build_patch` (kept for pure tests) derives the
  flat rows from those hunks via the shared `hunk_header_text` helper.
- `expand_hunk`/`collapse_hunk`/`expand_all_hunks_file` no longer clone the
  whole per-file hunk list per keypress: `hunk_allocations_override` previews
  one hunk's changed request, and expand-all computes caps directly from the
  borrowed hunks. Success stays allocation-based (no row-count checks).
- `collapse_hunk` now persists a lowered request even when the clamped
  allocation is unchanged (an occluded expansion), returning `true` and
  skipping the rebuild; a later sibling collapse no longer resurrects the
  discarded expansion. `expand_hunk` keeps its no-mutation no-op behavior.
- Quote relocation does one visible pass collecting start candidates and
  (multi-line) last-line hits then resolves each end with an indexed
  closest-end lookup (no rescan to EOF); the single-line path stays an inline
  scan, and the snapshot fallback keeps its multi-line-only last-line index,
  recorded-start fast path, and bounded last-line search. Behavior is
  unchanged for nearest/gapped matches.
- Cursor safety extended: stale/invalid comment reload, `select_comment`,
  `restore_row_cursor`, `edit_selected_comment`, and forge reply/edit all
  normalize the cursor via `nearest_non_fold_row`/`normalize_cursor` instead of
  a `rows.len()-1` fallback, so a bottom `Fold` row can never be selected.
- Tests: 133 pass (added occluded-collapse latent-request, multi-line hidden
  quote relocation, stale-comment reload normalization, stale edit/cancel fold
  stranding).

## Completed: clipboard copy + TUI clear-all state

- Lowercase `y` -> `copy_selection` copies the current diff line or `v` range
  as raw source lines (diff prefixes stripped) using `/usr/bin/pbcopy` or
  `pbcopy` on macOS, `wl-copy`/`xclip`/`xsel` on Linux, then an OSC 52
  terminal fallback; `$BLDIFF_CLIPBOARD` overrides (whitespace-split) and
  disables fallbacks. Status reports copied line count/failure and successful
  copy clears the range selection. Help/footer/example config/docs updated.
- `:= -> Clear all bldiff state` (`clear_all_state`, unbound palette command)
  (confirmed working interactively by the user)
  opens a `PickKind.ClearAllConfirm` picker; confirming removes `.git/bldiff`
  and resets comments/discussions, comment rows, cursor/scroll/range/reanchor,
  submit plan, picker/composer/search state, scope to uncommitted with no PR,
  forge choice/indicator, sync timer, and submission plan state. `Ui` tracks
  `state_epoch`/`state_present`; forge jobs carry the epoch, stale child
  results are ignored and active stale forge children are aborted in
  `poll_forge_child`. The main loop checks `state_root_exists` early each tick
  (before polling forge children) and `check_external_clear` resets the TUI
  when another process runs `bldiff clear`.

## Completed: PR discussions + sync controls (implemented)

- `Y` is bound to `sync_pr` by default (mirrored in example config; lowercase
  `y` now copies the selected line/range). `[forge] sync_interval = 0`
  (non-negative seconds; malformed/negative -> 0) drives the periodic sync
  scheduler in `app.blood`/`main.blood`. Sync also auto-queues once after PR
  picker selection and saved-PR restore when a forge is configured (idle
  requests queue; busy ones set `sync_auto_pending` and run when idle), and
  immediately after a successful TUI forge submission/review (`Send` job
  carries the PR id and queues a non-periodic sync on completion).
  Periodic sync requires PR scope + configured forge + interval > 0 + no
  forge/grammar job running/queued + no modal; deadline is measured from last
  completion, manual `Y` resets it, periodic no-change syncs leave status
  untouched, errors report.
- `Comment.remote_replies: Vec<RemoteReply>` (default `[]`,
  `@std.Json(omit_empty: true)`) and `remote_collapsed: bool = false` persist
  discussions as the single source of truth; volatile `forge_threads`/
  `thread_rows`/`cursor_thread` were removed. `reconcile_forge_threads`
  updates roots and replies (add/edit/delete/root deletion); `finish_forge_job`
  fills quotes/anchors, persists, and retires pending copies for matched and
  deleted synced comments. Pending local PR comments merge with incoming
  threads (including already-synced duplicate roots) by trimmed body + file,
  with incoming location/body/root overriding local, stale quote/anchor
  cleared for refill, duplicate pending copies dropped, and submission ids
  transferred; same-file merges work even if `mine` detection was unavailable.
  GitLab `line_range` is parsed into start/end ranges (new- or old-side;
  nullable `type` and extra fields are ignored), and
  `current_login` parses `glab api user` JSON (fallback for glab without
  `--jq`; gh also falls back to raw JSON). Range relocation (semantic or
  quote) returns the end row so local range comments and synced discussions
  render underneath the range end line. `R`/`E` operate on persisted
  comments (transient `ForgeThread` projection) through background child jobs
  with spinner feedback, then queue an immediate sync to refresh persisted
  state. Unanchored synced discussions render in bottom `PR
  discussions`, never stale comments; local stale notes remain separate.
- Visual states: agent notes keep todo/ask boxes (sealed notes muted grey);
  local PR comments are yellow `CommentNote` with `[PR comment]`/`[PR comment
  · pending]`; synced discussions use `discussion`/`discussion_bg` palette
  keys (default ANSI cyan 6 / 256-color 236), author header
  `@author · PR discussion · N replies` (`@me (you)`/`@author (you)` for
  mine), bulk reply indentation by `reply_indent`, `— @author` footers,
  collapse footer, and root range highlight/selection. `T` toggles the remote
  discussion layer; local comments always visible; discussions default visible
  and hiding persists for the TUI session.
- Tests: config `[forge] sync_interval` + example drift + palette keys + `Y`
  keybind; model reply JSON round-trip/legacy decode; forge reply reconcile
  add/edit/delete/root deletion; scheduler tests (0 off, PR scope only, modal/
  busy defer, no overlap, no-change status, manual reset); auto-sync once on
  selection/restore (none for local); rendering/key tests for all families,
  authors/(you), indentation, collapse, reply/edit, `T` visibility, and range
  highlight; remote root deletion retires pending submission copy; plus
  pending/incoming merge with location drift and duplicate pending drop,
  GitLab `line_range` parsing (including nullable line_range type), range-end
  anchoring for local and synced comments, immediate post-submit sync queue,
  reply separator row, background reply/edit spinner jobs, GitLab
  null-position replies, and login JSON fallback tests. Clipboard copy tests
  cover single-line/raw-range selection plus platform override command writing
  stdin plus base64/OSC 52 encoding; clear-all tests cover confirmation/cancel,
  full `.git/bldiff` removal, in-memory view/forge/scope/submit-plan reset,
  stale job epoch ignore, and external clear detection/reset. Clear-all was
  also confirmed interactively by the user. 116 tests pass.

## Recorded future ideas / bugs (next)

- **Async remote actions (done)**: PR listing, current-PR resolution, and
  own-comment deletion now run as background child jobs (`ListPrs`/`ResolvePr`/
  `Delete`) via the shared forge child pattern; see the section above.
- Hunk expansion/fold markers are implemented, including in-memory expansion
  persistence across reloads and hidden-by-default fold markers
  (`[ui] show_fold_markers`). Tying hunk expansion into review-progress marks
  belongs to the review-progress sidebar UX work (DESIGN §13), not the
  expansion follow-up.

## Remaining backlog after PR discussions + sync controls

Rough priority (details in DESIGN §9, §11, §12, §13):

1. Tune `bldiff skill` / markdown wording with real harnesses; concrete
   opencode slash-command example.
2. ~~Forge reliability refinements: retry-idempotent GitLab posting, thread
   resolve/unresolve, choosing among multiple own comments in a thread~~
   (done; see Latest). Tangled inline/threaded comments remain unavailable in
   its CLI.
3. ~~Remaining grammar follow-ups: prebuilt plugin downloads/registry, more
   built-in known grammars/tags, and tree-sitter syntax highlighting/structural
   movement using the same bridge/node stream.~~ (done; see Latest; deeper
   query-based highlighting/structural diff remain future polish.)
4. ~~File picker through `Picker`/`open_picker`/`paint_picker`; sticky file
   context in header; read-only LSP~~ (done; see Latest).
   (Collapsible files/hunks landed above; the review-progress sidebar with
   hunk/file reviewed marks is promoted to `## Next steps` above.)

Do not widen `package.blood` dependencies without checking `package.lock`; the
config parser is a deliberate TOML subset until settings grow. If adding
`pkg/tree_sitter`/`pkg/grammar` later, verify Blood 0.0.25 package/lock
availability and whether the native plugin path still covers the need first.
