<div align="center">

# 📒 CertLedger

**Safely append scanned-certificate data to a master Excel workbook.**
A desktop app and command-line tool with built-in validation, automatic backups, and one-step undo.

![Python](https://img.shields.io/badge/python-3.9%2B-blue?logo=python&logoColor=white)
![GUI](https://img.shields.io/badge/GUI-Tkinter-informational)
![Excel](https://img.shields.io/badge/Excel-.xlsm%20%7C%20.xlsx-217346?logo=microsoft-excel&logoColor=white)
![RTL](https://img.shields.io/badge/Arabic-RTL%20ready-success)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## Why CertLedger?

Certificate data extracted from scanned PDFs has to end up in a long-lived master workbook
(`2026.xlsm`) without breaking a single existing row. CertLedger takes a confirmed 4-column staging
workbook and, for every certificate, adds the **serial** (`الترتيب`) and the **certificate number**
(`رقم الشهاده`) on each row, checks everything, and only then writes, with a backup first.

## Features

- 🧭 **4-step wizard** with a clickable step indicator: Files → Certificates → Checks → Append
- 🌗 **Light and dark mode** (indigo accent), switch with `Ctrl+Shift+D`; your choice is remembered
- ✏️ **Full in-app editor**: edit names and registry numbers, add / delete / reorder / split / merge rows and certificates, search, find & replace, drag & drop
- ↩️ **Undo / redo** for every edit (`Ctrl+Z` / `Ctrl+Y`)
- 🔎 **Automatic checks** with plain-language explanations and "jump to row"
- 🛡️ **Safe saving**: temp-copy verification, timestamped backup, atomic replace, history log, undo
- 📤 **Export** to a fresh `.xlsx` without touching the master
- 🌍 **Arabic-aware**: RTL names, Arabic-Indic / Persian digits converted automatically
- 💾 **Drafts**: work is auto-saved and offered again when you reopen the same file
- ⌨️ **CLI** for scripted or headless use

## Installation

```bash
git clone https://github.com/<your-username>/certledger.git
cd certledger
pip install -r requirements.txt
```

Requires **Python 3.9+** with Tkinter (included in the python.org installers for Windows and macOS).
The only runtime dependency is [`openpyxl`](https://openpyxl.readthedocs.io/).

## Quick start

```bash
python run_certledger.py          # or double-click run_certledger.bat on Windows
python -m certledger gui          # same thing
```

1. **Files**: pick the AI staging file and the master, press *Load*. The serial continues automatically.
2. **Certificates**: *Suggest grouping*, review / merge / split, then *Paste certificate numbers…*.
3. **Checks**: read what the app found; double-click a line to jump to the row.
4. **Save**: *Append to the master* (backup → verify → atomic replace) or *Export as .xlsx*.

If the staging file already has the certificate number in column D of a block's first row, it is used
automatically and consecutive blocks with the same number are merged.

### Keyboard shortcuts

| Key | Action |
|---|---|
| `Enter` / `Tab` / `Esc` | Save and move down / move right / cancel cell edit |
| `Ctrl+F` | Search |
| `F8` | Jump to next problem |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo |
| `Ctrl` + mouse wheel | Change text size |
| `Ctrl+Shift+D` | Toggle light / dark mode |
| `F1` | Quick guide |

## Command line

```bash
python -m certledger check  --staging stage.xlsx --master 2026.xlsm --certs 177273,177274
python -m certledger append --staging stage.xlsx --master 2026.xlsm --certs 177273,177274
python -m certledger append ... --copy-to 2026_new.xlsm     # leave the master untouched
python -m certledger append ... --export-xlsx               # new .xlsx in certledger_exports/
python -m certledger append ... --suggest-groups            # group pages by fullness first
python -m certledger append ... --allow-warnings
python -m certledger undo   --master 2026.xlsm
```

`--certs` takes one number per certificate group, in order.
Exit codes: `0` ok · `1` errors · `2` warnings need `--allow-warnings`.

## Safety

Nothing is written until the checks have no errors **and** a temporary copy verifies
(old rows unchanged, new rows exactly as planned, macros still present). A timestamped backup goes to
`certledger_backups/` next to the master and every append is logged in `certledger_history.jsonl`.
The app refuses to write while Excel has the file open, or if the master changed after it was loaded.

> **Privacy:** the `.gitignore` excludes `*.xlsx`, `*.xlsm`, `*.pdf` and backups so real client data is never committed.

## Project layout

```
certledger/        core logic (no UI)
certledger/gui/    Tkinter interface
tests/             pytest suite
docs/DESIGN.md     master layout facts, check catalogue, safety rules, wireframes
```

## Development

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

See [CHANGELOG.md](CHANGELOG.md) for release history.

## License

Released under the [MIT License](LICENSE).
