# bldiff handoff — v0.2.1 complete

bldiff is a terminal diff reviewer for agentic coding loops, written in
[Blood](https://github.com/anomalyco/blood) (pinned at **0.0.25** via flake +
`package.lock`). This repo is at **v0.2.1**. Read `README.org` first, then
`DESIGN.org` (§8 TUI/keymap, §9 roadmap, §11 open questions, §12 status,
§14 config).

## State at v0.2.1

Repo layout (all Blood source at package root):

- `model.blood` + `model_tests.blood` — review data and markdown renderer.
- `repo.blood` + `repo_tests.blood` — eight review scopes via bundled
  `pkg/git`, row building, `relocate`, commit/branch lists.
- `store.blood` + `store_tests.blood` — `.git/bldiff/` state, submissions
  (sealing live drafts while skipping stale ids), cursors, and `clear_state`.
- `ipc.blood` — per-repo Unix socket (`show`, `next`, `ping`).
- `config.blood` + `config_tests.blood` — `bldiff.toml` discovery, palette
  parser, `[keys]` parser, `color_keys()`, `load_config`.
- `keys.blood` + `keys_tests.blood` — command registry, default keymap, key
  token/sequence parsing, keybind overrides with command chains, matching.
- `input.blood` + `input_tests.blood` — shared readline layer + kill ring.
- `editor.blood` + `editor_tests.blood` — `$EDITOR` hand-off helpers and
  temp-file body roundtrip.
- `app.blood` + `app_tests.blood` — `Ui`, data-driven key dispatch, command
  palette, keybind list, cursor selection of whole comment boxes, search,
  draft edit/delete/clear, stale-comment visibility and send skipping,
  centering (`z`), pickers, wrapping, `build_lines`, `paint`.
- `main.blood` — CLI verbs and TUI host loop; `run_tui` loads
  `ConfigFile` (palette + keybinds) and closes/reopens the host around an
  `EditorJob` with the same `Ui`.
- `example-config/bldiff.toml` — gruvsimple palette (including
  `comment_bg = "#2e2e2e"`, `comment_selected_bg = "#363636"`,
  `comment_selected_border = "#d4be98"`, `cursor_bg = "#3c3836"`) and a
  `[keys]` table mirroring every default normal-mode keybind; the `[`/`]`
  navigation bindings chain movement + `center`.

Build and verify:

```sh
cd /Users/tommy/Projects/bldiff
blood check
blood test           # 32 tests, all pass
blood build -o bldiff
./bldiff --version   # 0.2.1
```

No pty in the agent sandbox; UI tests drive `Ui` and `on_key` headlessly.
Editor suspend/reopen was verified manually by the author.

## Remaining backlog (rough priority)

1. Manual re-anchoring for stale comments is still open (stale comments are
   now visible with location/quote, editable/deletable as drafts, and skipped
   by `s`; `DESIGN.org` §11/§12).
2. A harness snippet (skill / AGENTS.md style) teaching an agent to call
   `bldiff wait` and honour `[todo]` vs `[question]`; tune the markdown
   header wording with real harnesses.
3. Forge sinks: `bldiff submit --gh|--glab` as another consumer of the same
   submissions (per-consumer cursor; map file/side/lines/body to PR/MR
   inline comments from the merge-base snapshot).
4. Semantic anchors (tree-sitter node + quote fallback), then tree-sitter
   highlighting and structural movement.
5. File picker through the existing `Picker`/`open_picker`/`paint_picker`;
   collapsible files/hunks; review-progress sidebar with hunk/file reviewed
   marks; sticky file context in header; read-only LSP last.

Don't widen `package.blood` dependencies without checking `package.lock`;
the config parser is a deliberate TOML subset until settings grow.
