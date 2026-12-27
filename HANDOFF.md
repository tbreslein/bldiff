# bldiff handoff — next task: v0.2 input completion + `$EDITOR` hand-off

You are picking up **bldiff** ("Blood Line Diff"), a terminal diff reviewer for
agentic coding loops, written in [Blood](https://github.com/anomalyco/blood)
(pinned at **0.0.25** via flake + `package.lock`). This repo is at tag
**v0.1**. Read `README.org` first, then `DESIGN.org` — especially §8 (TUI),
§9 (roadmap), §11 (open questions), §12 (v0.1 status and gaps) and §14
(config).

## What bldiff is

Two panes side by side: bldiff (this TUI) and any CLI agent harness (opencode
is the author's daily driver). You review a git diff, leave `todo` and
`question` comments on lines/ranges, press `s` to seal them into an immutable
submission, and the agent receives it by running `bldiff wait` (markdown or
`--json`). `bldiff show <path[:line]>` and `bldiff next` move the running TUI
from the CLI. Comments are drafts until sent. All state is local in
`<git-dir>/bldiff/`; nothing is committed or pushed.

Repo layout (all files are Blood source at the package root):

- `model.blood` — `Kind`, `Side`, `Comment`, `StateData`, `Submission`,
  `render_markdown`; `model_tests.blood`.
- `repo.blood` — the eight review scopes via bundled `pkg/git`
  (`load_review`), row building (`build_patch`, `Assembler`), `relocate`,
  commit/branch listing for pickers; `repo_tests.blood`.
- `store.blood` — `.git/bldiff/` layout (branch-keyed drafts,
  `submissions/<id>.json`, `consumers/<name>.cursor`); `store_tests.blood`.
- `ipc.blood` — per-repo Unix socket, one-line commands (`show`, `next`,
  `ping`).
- `config.blood` — `bldiff.toml` discovery + TOML-subset `[colors]` parser,
  `default_palette()`, `color_keys()`; `config_tests.blood`.
- `app.blood` — `Ui` state, `Palette`, key handling (`on_key` →
  `handle_picker` / `handle_composer` / `handle_normal`), pickers, text
  wrapping (`wrap_chunks`), `build_lines`, `paint` into a `terminal.Grid`
  through the `pkg/tui` runtime; `app_tests.blood`.
- `main.blood` — CLI (`show`, `next`, `wait [--json]`, `--config`,
  `--help`, `--version`), TUI host loop (`run_tui`: alt screen, input decode,
  socket poll, 500 ms dirty check, render/flush).
- `example-config/bldiff.toml` — the gruvsimple-based palette; a test checks
  it lists every key in `color_keys()`.
- `DESIGN.org`, `README.org`, this file.

## Build and verify

```sh
cd /Users/tommy/Projects/bldiff
blood pkg fetch      # only if the package cache lacks receipts (official lock, v0.0.25)
blood check          # ok
blood test           # 15 tests, all pass
blood build -o bldiff
./bldiff --help
```

Useful facts:

- `package.lock` pins the official Blood `v0.0.25` tag
  (`427981f4d5a53da52eaa1f70b75170bd23c2de46`) and its blake3 tree hashes.
  `blood pkg fetch` has already been run in this checkout. Don't regenerate
  the lock unless you deliberately change dependencies.
- Tests are headless and run from the package root. There is **no pty** in
  the agent sandbox (tmux/script fail to fork/openpty), so the agent cannot
  drive the real TUI. Everything that can be tested headlessly (pure `Ui`
  functions, `on_key`, `build_lines`, store/config, temp git repos) is
  covered by tests; suspend/resume behavior must be verified manually by
  the user with steps you write in your final report.
- Known local state: an untracked `openbox.png` is a reference screenshot
  used to pick `panel_bg` (`#363636`); ignore or delete it, don't commit it.
- `blood lint` reports a few advisory warnings (silent catches for
  dirty-check/cleanup, unnecessary `needs`/clones in tests); not errors.
- Blood language traps you will hit: no `let mut` (locals are mutable until
  borrowed), `str` has no `+` (interpolate or push), functions must declare
  `needs { service }` / `fails { error }` for everything they call/raise,
  pattern binds can't be `mut`, move out of a mut parameter field must be
  put back on every exit path, `mut x: T` method receivers. Load the Blood
  skill if available (in the author's opencode setup it documents the
  syntax/std and the `blood` CLI; `blood guide` / `blood show --docs` also
  help). Package sources for 0.0.25 (pkg/tui, pkg/terminal, pkg/git) can be
  read from GitHub tag `v0.0.25` if you need exact APIs — `pkg/tui`'s
  `input.blood` documents `TextInputState`.

## Next task (do this)

**Milestone v0.2: complete the input layer — missing readline keys and the
two `$EDITOR` hand-offs.** These were promised in DESIGN §8/§9/§12 and are
the only stubs inside the core review loop. Do them in this order.

### 1. Readline completeness

Today the comment composer and the picker query call
`tui.TextInputState.handle_key` directly. That already gives Ctrl-a/e/k/u/w,
Ctrl-z undo, Ctrl-Shift-z / Ctrl-y redo, Alt/Ctrl+←/→ word moves, Home/End,
arrows, Ctrl-j newline, Enter submit, Esc cancel. Missing and requested
(DESIGN §9 "First follow-up — readline completeness"):

- `Ctrl-b` / `Ctrl-f` — move left/right one grapheme.
- `Alt-b` / `Alt-f` — move word left/right.
- `Alt-d` — delete word forward.
- `Alt-Backspace` — delete word back.
- A small **kill ring**: `Ctrl-k`, `Ctrl-u`, `Ctrl-w` and the Alt kills push
  the killed text; `Ctrl-y` yanks the most recent kill at the caret; `Alt-y`
  (optional) cycles older kills. Because `Ctrl-y` is currently redo inside
  `pkg/tui`, make `Ctrl-y` yank here and keep redo on `Ctrl-Shift-z`; note
  the change in README/DESIGN.

Put this in one shared helper in `app.blood` (or a new `input.blood` +
`input_tests.blood` if it keeps `app.blood` cleaner), e.g.
`fn edit_key(mut text: tui.TextInputState, ring: ..., code: u32, mods: u8, kind: u8) -> tui.InputAction`.
Intercept these keys before `TextInputState.handle_key`; use its public API
(`text()`, `caret()`, `insert()`, `replace_range(start, end, text)`,
`set_text()`, `rev()`) for the new operations. Keep word semantics sensible
for paths/identifiers. Apply the helper to **both** the comment composer
(`handle_composer`) and the picker query (`handle_picker`) so editing feels
identical. The kill ring can live on `Ui`.

Acceptance: new unit tests drive the helper with `code`/`mods` values
covering Ctrl-b/f, Alt-b/f, Alt-d, Alt-Backspace, kill-then-Ctrl-y roundtrip
(including multiple kills in the ring), undo/redo still working, and all
existing 15 tests stay green with `blood check`, `blood test`,
`blood build -o bldiff`.

### 2. `$EDITOR` hand-off — the two stubs

- `e` in normal mode (`handle_normal` in `app.blood`): open the file under
  the cursor at its line in the user's editor, lazygit-style. Resolve the
  editor as `$VISUAL` then `$EDITOR` then `vi`; run it from the repo root
  (`ui.root`) on `ui.review.files[row.file_index].path` with a line argument
  (`+N`, vim-compatible; use the anchor line for Add/Ctx, old line for Del).
  When the editor exits, redraw the TUI.
- `Ctrl-o` inside the comment composer (`handle_composer`): write the
  current body to a temp file (under `std.sys.temp_dir()`), run the editor
  on it, and on exit 0 read the file back into the composer text (cursor at
  end); on non-zero exit keep the old body and show a status message;
  delete the temp file afterwards. While editing, the TUI terminal must be
  restored (raw mode off, alt screen/mouse/kitty modes off) and re-entered
  afterwards; the `Ui` state must survive untouched (except composer text).

The tricky part is suspending the living `terminal.Host` / `tui.Runtime` in
`main.blood` (`run_tui`). Investigate `pkg/terminal` and `pkg/tui` 0.0.25
(host mode application/teardown; `host.apply(mut rt.modes)`,
`terminal.Host.close`, `tui.open_host`). If a clean suspend of the existing
host is awkward, the acceptable fallback is: close the host, run the editor
with inherited stdio (`std.sys.Process.run` / `Command` streams), then
open a fresh host + `tui.Runtime` and continue the loop with the same `Ui`
(re-bind the socket listener only if needed; the `Ui` and socket path are
independent). Never lose the `Ui` state.

Testing: build the editor command/argv in a pure helper and test that
(path, line, editor env selection, fallback). For the `Ctrl-o` roundtrip,
call the helper logic (temp file write + read back) with a fake editor —
e.g. `sh -c 'printf "edited text\n" > "$1"' sh` — in a temp dir; no pty
needed. The real terminal suspend/restore can only be verified by the user
interactively: include exact manual steps in your final report (run TUI,
press `e` on a line, edit, save/quit; press `t`, type, Ctrl-o, edit, save,
confirm text returned; confirm redraw, socket `bldiff show` still works
afterwards, quit restores terminal).

### 3. Docs

- `README.org`: move `e` and composer `Ctrl-o` from the not-implemented
  note into the key tables; list the new readline keys and `Ctrl-y` yank.
- `DESIGN.org`: §8 (remove "still stubbed", update readline lists), §9
  roadmap status, §12 status + known gaps (remove those two gaps), and
  §11 if the kill-ring choice settles anything.
- Update/replace `HANDOFF.md` for the next task when done.

## Backlog after this task

In rough priority order (details in DESIGN §9, §11, §12, §13):

1. `/` search in the diff.
2. Stale-comment policy (today stale comments stay in state, are hidden, and
   a stale draft is still sealed by `s`) and editing/deleting saved drafts.
3. A harness snippet (skill / AGENTS.md style) teaching an agent to call
   `bldiff wait` and honour `[todo]` vs `[question]`; tune the markdown
   header wording with real harnesses.
4. Forge sinks: `bldiff submit --gh|--glab` as another consumer of the same
   submissions (per-consumer cursor; map file/side/lines/body to PR/MR
   inline comments from the merge-base snapshot).
5. Semantic anchors (tree-sitter node + quote fallback), then tree-sitter
   highlighting and structural movement.
6. File picker through the existing `Picker`/`open_picker`/`paint_picker`
   widget; collapsible files/hunks; review-progress sidebar with hunk/file
   reviewed marks; sticky file context in the header; read-only LSP
   (goto-definition, docs) last.

Do not widen `package.blood` dependencies without checking `package.lock`;
the parser/config is a deliberate TOML subset until settings grow (then
bundled `pkg/toml` is available).
