# CertLedger — Design

Project: **CertLedger** (formerly "Certificate Appender") — appends a confirmed, 4‑column staging workbook
(produced from scanned PDFs) to the client's master workbook (`2026.xlsm`),
adding `الترتيب` (serial) and `رقم الشهاده` (certificate number) per certificate.

---------------------------------------------------------------------

## 1. Goal and scope

**In scope**
- Read the staging workbook (header / blank / rows / blank, repeated per PDF page).
- Let the user group PDF pages into certificates and type each certificate number.
- Auto-assign `الترتيب` = last serial in the master + 1, +2, …
- Validate, cross-check against history, preview, then append **safely**.
- Backup + undo + history log.
- Desktop GUI (Tkinter), no internet, no OCR.

**Out of scope (for now)**
- Reading the PDF itself / OCR (done upstream, then confirmed manually).
- Editing names inside the app (future: review screen with page image).
- Changing the client's form or fonts: the app **clones** the style from the master.

---------------------------------------------------------------------

## 2. Facts taken from the real `2026.xlsm`

| Item | Value |
|---|---|
| Sheets | `ورقة1` (data), `ورقة2`, `ورقة3` (empty) |
| Direction | Right-to-left |
| Merged cells | `A1:D1`, `A2:D2`, `A3:D6` (A3 = year `2026`) |
| First header row | 7 |
| Groups (certificates) | 116, last serial 116, last cert 177272 |
| Last data row | 3940 (rows 3941–3942 blank, height 30) |
| Column widths | A 54.14, B 28, C 11.14, D 17.57 |
| Font | Calibri 20 (header: bold red `FFFF0000`, centered; col D bold) |
| Row height | 30 on every used row |
| Macros | `vbaProject.bin` present (looks like default empty modules) |

### Layout of one group (certificate)

```
row n      header   الاسم | رقم السجل التجاري | الترتيب | رقم الشهاده
row n+1    blank
row n+2…   data     name  | registry          | serial  | cert      (serial & cert repeated on EVERY row)
row last+1 blank
row last+2 next group's header …
```

**Important:** one group = one certificate. A certificate may span several PDF
pages, so staging "page groups" (blocks) must be mergeable into one certificate.

---------------------------------------------------------------------

## 3. Architecture

```
python -m certledger ──► certledger.cli ──────────────┐
run_certledger.py ────► certledger.gui.app (Tkinter)  │
                                  │                    │
                                  ▼                    ▼
                        certledger.workflow  (controller, no UI; tests drive this)
                                  │
   ┌──────────────┬───────────────┼──────────────┬───────────────┐
   ▼              ▼               ▼              ▼               ▼
staging_reader  master_inspector  grouping   validation /     writer
                                             consistency       │
                                                        files + history
```

| Module | Responsibility |
|---|---|
| `config.py` | Headers, column numbers, thresholds, file names |
| `errors.py` | `StagingError`, `MasterError`, `PlanError`, `AppendError` (all `CertLedgerError`) |
| `models.py` | Dataclasses: `Row`, `Block`, `GroupSpec`, `CertGroup`, `Plan`, `Issue`, `MasterInfo` |
| `textutil.py` | Arabic text normalisation (comparison only), number parsing, digit conversion |
| `staging_reader.py` | Staging workbook → list of `Block` |
| `master_inspector.py` | Master workbook → `MasterInfo` (last row, serial, cert, templates, history) |
| `grouping.py` | Auto-group, merge, split, build `Plan` with serials |
| `validation.py` | Format checks on rows and on the plan |
| `consistency.py` | History cross-check, in-batch duplicates, re-append detection |
| `files.py` | sha256, backups, Excel lock-file detection |
| `history.py` | JSON-lines log, "already appended" and "last undoable" lookup |
| `writer.py` | Write, verify, atomic replace, undo |
| `workflow.py` | Orchestrates everything for the GUI and CLI |
| `cli.py` | `check`, `append`, `undo`, `gui` sub-commands |
| `explain.py` | Plain-language title / meaning / action for every check code |
| `settings.py` | Remembers recent files, window size, text size (`~/.certledger/settings.json`) |
| `gui/app.py` | Window, step bar, menus, shortcuts, live checks, navigation |
| `gui/app.py` · `gui/name_editor.py` | The window (four tabs) and the word-by-word name editor |
| `gui/theme.py` · `gui/widgets.py` · `gui/texts.py` | Colours/fonts/ttk styles, reusable widgets (tooltip, banner, tables, drag & drop, inline cell editor), help texts |

Design rules:
1. Logic never imports Tkinter. Only `certledger/gui/` does.
2. Names are never altered when written (only stripped). Normalisation is for comparing.
3. The master's own rows/styles are the single source of truth for formatting.

---------------------------------------------------------------------

## 4. Workflow

1. **Files** – choose staging file + master file → app reads both.
2. **Certificates** – one row per certificate group; merge pages, split, type cert number.
   Optional shortcut: cert number pre-typed in column D of the staging file is used as a hint
   (consecutive blocks with the same hint are merged automatically).
3. **Checks** – errors block the append; warnings need confirmation.
4. **Append** – summary → backup → write → verify → replace → log.
   Option: save as a copy instead of touching the master. **Undo last append** available.

---------------------------------------------------------------------

## 5. Check catalogue

| Code | Severity | Meaning |
|---|---|---|
| `EMPTY_NAME` | error | Name cell empty |
| `EMPTY_REG` | error | Registry number empty |
| `BAD_REG` | error | Not a positive whole number (or non-Western digits) |
| `LEADING_ZERO_REG` | warning | Kept as text to preserve the zero |
| `NAME_HAS_LATIN` | warning | Latin letters in a name |
| `NAME_HAS_DIGIT` | warning | Digits in a name |
| `NAME_ODD_CHAR` | warning | Unexpected symbols |
| `NAME_ONE_WORD` | warning | Only one word |
| `NAME_DOUBLE_SPACE` | info | Double space inside a name |
| `EMPTY_GROUP` | error | Certificate with no rows |
| `MISSING_CERT` | error | No certificate number |
| `BAD_CERT` | error | Certificate number ≤ 0 |
| `CERT_ODD_LENGTH` | warning | More than 7 digits |
| `CERT_IN_TARGET` | warning | Certificate number already in master |
| `CERT_DUPLICATE_IN_PLAN` | warning | Same number used by two groups (maybe forgot to merge) |
| `REG_NAME_SPELLING` | warning | Known registry number, name spelled differently (similar) |
| `REG_NAME_DIFFERENT` | warning | Known registry number, name very different |
| `NAME_REG_DIFFERENT` | warning | Known name, new registry number |
| `DUP_IN_BATCH` | info | Same name+registry repeated inside this batch (often legitimate) |
| `REAPPEND_SUSPECTED` | warning | First rows already appear in master |
| `SOURCE_ALREADY_APPENDED` | warning | Same staging file already appended (history log) |

---------------------------------------------------------------------

## 6. Safety rules

1. Never write into the master until validation passes **and** the saved temp file verifies.
2. Verification = old rows byte-for-byte equal (values), new rows equal expected, macros still inside.
3. Timestamped backup before replacing; atomic `os.replace`.
4. Refuse if Excel has the file open (`~$name` lock file) or if the master changed since inspection.
5. Every append logged with sha256 of the result → undo is refused if the file was modified afterwards (unless forced).

---------------------------------------------------------------------

## 7. GUI

```
[ 1 Files › 2 Certificates › 3 Checks › 4 Save ]                         (step bar, header)
[ help banner: what this step is for, "Show details" ]

2 Certificates   [Undo][Redo] [Suggest grouping][Paste numbers…][Start over][Next issue]   Find: [____] ◀ ▶
                 ┌ Certificates ──────────────┐   ┌ Certificate #N (serial, rows, PDF pages) ──────┐
                 │ [+ Add][Delete][▲][▼][Merge↓]│   │ [+ Row][Delete][▲][▼][Split][Move to…]        │
                 │ # Serial Cert Rows Name Status│   │ # Name  Registry  From  flag  (edit in place) │
                 │ Certificate number: [____] ⏎ │   │ message for the selected row                  │
                 └──────────────────────────────┘   └───────────────────────────────────────────────┘
[ footer: status message · ✖ errors ⚠ warnings ⓘ notes · Back · Next ]
```

Editing model: a certificate is a `GroupSpec`. It starts as a set of untouched staging blocks (`rows is None`);
the first edit copies the rows into the group (`rows`). Every mutating `Workflow` call stores a snapshot first,
so undo / redo is a stack of groupings. Serial numbers are never stored: they are `last_serial + 1 + position`.
Live checks run (debounced) on the plan exactly as it would be written, and each `Issue` carries its group and row.
Arabic text is never put inside English sentences in the tables (`Issue.short` + `Issue.extra`), because Tk does not
lay out mixed right-to-left / left-to-right text well.

---------------------------------------------------------------------

## 8. Tests

Run everything with `python -m pytest -q`.

| File | Covers |
|---|---|
| `tests/test_textutil.py` | normalisation, number parsing |
| `tests/test_staging_reader.py` | staging workbook reading |
| `tests/test_master_inspector.py` | master layout detection |
| `tests/test_grouping_validation.py` | grouping, merge/split, check catalogue |
| `tests/test_consistency.py` | history cross-checks |
| `tests/test_writer.py` | append, style cloning, verify, backup, undo, safety refusals |
| `tests/test_xlsm_macros.py` | `vbaProject.bin` survives an append |
| `tests/test_export.py` | export as .xlsx: location, macro-free output, master untouched |
| `tests/test_workflow.py` | end-to-end controller flow |
| `tests/test_cli.py` | command line |
| `tests/test_gui_smoke.py` | GUI builds (skipped without Tk / display) |
| `tests/test_real_master_optional.py` | real file check (needs `CERTLEDGER_REAL_MASTER`) |

---------------------------------------------------------------------

## 9. Assumptions / defaults (change if wrong)

- One certificate = one group in the master; may span several staging pages.
- Serial = last serial in master + 1.
- Certificate numbers are typed by the user (or pre-filled in column D of the staging file).
- Master is `.xlsx` or `.xlsm`; first sheet is the data sheet unless chosen.
- Duplicates inside a batch are normal in this data → info only.

## 10. Fixes made when the project was completed

- The post-save verifier expected the last blank spacer row to be present in the read-back sheet;
  openpyxl does not return rows that only carry a height, so **every append would have been refused**.
  The verifier now pads before comparing.
- Duplicate files (`constants (1).py`, `__init__ (1).py`) removed; missing `gui/` package, `tests/`,
  entry points and packaging added; the flat layout (imports expected a `cert_appender` package) rebuilt.
- Arabic-Indic / Persian digits are accepted when typing certificate numbers.

## 11. Known limitations

- `openpyxl` keeps macros (`keep_vba`) but would drop images/charts/form controls; the current master has none.
  The append refuses nothing here, but the optional real-file test checks that macros survive.
- Tk renders Arabic fine on Windows; on Linux builds without bidi support Arabic can appear reversed (data is unaffected).
