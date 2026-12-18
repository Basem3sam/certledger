# Changelog

## Unreleased
- **New design system (stage 3):** indigo accent, flat modern buttons / inputs / cards, new header with logo mark,
  clickable **step indicator** replacing the notebook tabs, calmer tooltips and tip banners, larger stat tiles.
- **Dark mode:** View ▸ Dark mode, the header button or `Ctrl+Shift+D`; switches live (no restart) and is remembered
  in `settings.json` (`theme`). Both palettes meet WCAG AA text contrast.
- Removed unused legacy modules (`page_*.py`, `helptext.py`) that no longer matched the theme API.

## 0.3.0
- **GUI redesign:** new look (header, styled tabs, cards, status bar), explanation banners on every step, tooltips on
  every button, a quick guide (F1), a keyboard-shortcut list and a "What do the checks mean?" glossary.
  Selecting a check shows what it means and how to fix it; double-clicking it jumps to the exact row.
- **Full editing in the GUI:** edit names and registry numbers, add / delete / reorder rows, move rows between
  certificates (buttons, menu or drag & drop), create / delete / merge / split / reorder certificates (drag & drop
  too), sort, find & replace in names. Undo / redo (Ctrl+Z / Ctrl+Y) for every change.
- **Search** across names, registry numbers and certificate numbers; red / amber / green status per certificate and
  per row; live summary ("12 certificates · 389 rows · 2 need attention").
- **Master data tab:** read-only viewer of the master with search, plus a preview of exactly where the pending rows
  will be written.
- **Start without a staging file:** type a whole batch by hand.
- **Drafts:** work is auto-saved to `~/.certledger/drafts` and offered again when the same staging file is loaded;
  File ▸ Save draft / Open draft. Window size and recent files are remembered (`~/.certledger/settings.json`,
  override the folder with `CERTLEDGER_HOME`).
- **Arabic-safe name editing:** Tk text boxes cannot place the caret or select text correctly in right-to-left
  text, so names are now edited word by word (click a word, retype it) with a live preview that shows the real text.
- **Fix:** double-clicking a cell opened the inline editor and Tk's own click handler closed it again at once.
- **Fix:** `&&` was shown literally in two menu labels.
- Registry numbers typed in Arabic-Indic / Persian digits are converted automatically.
- New `Workflow` editing API (`update_row`, `add_row`, `delete_rows`, `move_row(s)`, `shift_rows`, `sort_rows`,
  `replace_text`, `add_group`, `delete_group`, `move_group`, `shift_groups`, `sort_groups_by_cert`, `split_at_row`,
  `undo_edit` / `redo_edit`, `matching_groups`, `draft_dict` / `apply_draft`, `start_manual_batch`);
  `Block.manual` marks certificates created by hand. New tests in `tests/test_editing.py`.

## 0.2.0
- **Suggest grouping** (page-fullness heuristic) and **Paste certificate numbers** in the GUI; `--suggest-groups` on the CLI.
- Verified end-to-end against the real 2026 master and a real AI batch.
- **Export as .xlsx** (GUI option, `--export-xlsx`, `Workflow.export_xlsx`): writes a new macro-free file to
  `certledger_exports/` next to the master by default, or to a chosen folder; master untouched.
- Renamed project to **CertLedger** (package `certledger`); modules and public names renamed
  (see `docs/DESIGN.md` for the new module map).
- Rebuilt a proper package layout; added `gui/`, `__main__`, entry scripts, `pyproject.toml`.
- **Fix:** post-save verification no longer rejects every append (trailing blank row).
- New command line (`check`, `append`, `undo`, `gui`).
- GUI: checks run automatically when opening the Checks tab, Enter applies a certificate number,
  first name shown per group.
- Arabic-Indic / Persian digits accepted for certificate numbers.
- Full test suite (macro preservation included).

## 0.1.0
- Initial version (stages 0-7 of the original plan).
