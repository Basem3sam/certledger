"""Help texts shown inside the app (tips, check explanations, guide, shortcuts)."""
from __future__ import annotations

# key -> (title, text)
TAB_HELP = {
    "files": (
        "Step 1 · Choose your files",
        "Pick the staging workbook (the 4-column Excel made from the scanned PDFs) and the client's master "
        "workbook (for example 2026.xlsm), then press “Load files”. Nothing is changed in this step.\n"
        "No staging file? Press “Start without a staging file” and type the certificates by hand.",
    ),
    "certs": (
        "Step 2 · Build the certificates",
        "Each line on the left is ONE certificate = one group in the master. Select it to see and fix its rows "
        "on the right.\n"
        "•  Double-click a name (or press F2) to fix it word by word; double-click a registry number to edit it.     "
        "•  Drag a certificate up/down to reorder it; drag "
        "rows onto another certificate to move them.\n"
        "•  Type the certificate number under the list and press Enter: it jumps to the next certificate.     "
        "•  Ctrl+Z undoes any change, and your work is auto-saved as a draft.\n"
        "Colours: red = something is missing or wrong, amber = worth a look, ✓ = ready.",
    ),
    "checks": (
        "Step 3 · Review the checks",
        "Errors (red) must be fixed before anything can be written. Warnings (amber) look suspicious but are "
        "allowed — you confirm them later. Notes (grey) are information only.\n"
        "Select a line to read what it means and how to fix it. Double-click it to jump to the exact row.",
    ),
    "append": (
        "Step 4 · Append or export",
        "“Append to the master” adds the new certificates after the last row of the master. Before writing, "
        "CertLedger saves and verifies a temporary copy, then keeps a timestamped backup in certledger_backups/ "
        "next to the master. “Undo last append” restores that backup.\n"
        "“Export” writes a brand-new .xlsx file instead and never touches the master (macros are not included "
        "in an .xlsx).",
    ),
    "master": (
        "Master data (read-only)",
        "This is the master workbook exactly as it is on disk. Use the search box to look up a name, registry "
        "number or certificate number. Tick “Show the new rows too” to preview where your pending certificates "
        "will land (blue). Nothing here can be edited.",
    ),
}

# code -> (title, what it means, how to fix)
CHECK_HELP = {
    "EMPTY_NAME": ("Empty name", "A row has no name.",
                   "Double-click the Name cell and type it, or delete the row."),
    "EMPTY_REG": ("Empty registry number", "A row has no registry number (رقم السجل التجاري).",
                  "Double-click the Registry cell and type it, or delete the row."),
    "BAD_REG": ("Invalid registry number", "The registry number is not a positive whole number.",
                "Edit the cell so it only contains digits. Arabic-Indic digits are converted automatically."),
    "LEADING_ZERO_REG": ("Registry starts with 0", "The number starts with a zero, so it is kept as text to "
                         "preserve the zero.", "Usually fine. Check the original certificate if unsure."),
    "NAME_HAS_LATIN": ("Latin letters in a name", "The name contains English letters, which is unusual here.",
                       "Check the scan: it is often an OCR mistake. Edit the name if needed."),
    "NAME_HAS_DIGIT": ("Digits in a name", "The name contains digits.",
                       "Check the scan for an OCR mistake (a letter read as a number)."),
    "NAME_ODD_CHAR": ("Unexpected symbols", "The name contains characters that are not letters, digits or "
                      "common punctuation.", "Remove the stray symbol if it is an OCR artefact."),
    "NAME_ONE_WORD": ("Only one word", "The name has a single word; most names have at least two.",
                      "Check whether part of the name was cut off at a page border."),
    "NAME_DOUBLE_SPACE": ("Double space", "There are two spaces in a row inside the name.",
                          "Harmless. Edit the name if you want it tidy."),
    "EMPTY_GROUP": ("Certificate without rows", "A certificate has no rows.",
                    "Add rows to it, or delete the certificate."),
    "MISSING_CERT": ("Missing certificate number", "A certificate has no number (رقم الشهاده).",
                     "Select it, type the number under the list and press Enter."),
    "BAD_CERT": ("Invalid certificate number", "The certificate number must be greater than zero.",
                 "Type the correct number."),
    "CERT_ODD_LENGTH": ("Unusual certificate length", "The number has more digits than expected (up to 7).",
                        "Check for a typo such as an extra digit."),
    "CERT_IN_TARGET": ("Certificate already in the master", "This certificate number already exists in the "
                       "master.", "Check for a typo. If you really are adding to the same certificate, "
                       "you can continue."),
    "CERT_DUPLICATE_IN_PLAN": ("Same certificate number twice", "Two certificates in this batch use the same "
                               "number.", "You may have forgotten to merge pages: use “Merge with next”. "
                               "Otherwise fix the number."),
    "REG_NAME_SPELLING": ("Name spelled differently", "This registry number is already in the master with a "
                          "very similar name.", "Compare both spellings and make them match if it is the "
                          "same company."),
    "REG_NAME_DIFFERENT": ("Registry belongs to another name", "This registry number is in the master under "
                           "a very different name.", "Check the registry number on the scan: one of the two "
                           "is probably wrong."),
    "NAME_REG_DIFFERENT": ("Known name, new registry number", "This name exists in the master with another "
                           "registry number.", "Check the registry number on the scan."),
    "DUP_IN_BATCH": ("Repeated in this batch", "The same name and registry number appear more than once in "
                     "this batch.", "Often legitimate (one company, several certificates). Nothing to do."),
    "REAPPEND_SUSPECTED": ("Possibly appended before", "The first rows of this batch are already in the "
                           "master.", "Make sure you are not adding the same file twice."),
    "SOURCE_ALREADY_APPENDED": ("File already appended", "This exact staging file was appended to this "
                                "master before.", "Continue only if you know it is intended."),
    "PLAN_INVALID": ("Certificates do not match the pages", "The certificate list is inconsistent.",
                     "Use Tools ▸ Suggest grouping, or reload the files."),
}

GUIDE = """## What CertLedger does
It takes the staging workbook (made from the scanned PDFs) and adds it to the end of the client's master workbook. For every certificate it writes the serial (الترتيب) and the certificate number (رقم الشهاده) on every row, checks everything, makes a backup and verifies the saved file.

## The four steps
1. Files — choose the staging file and the master, press Load. Or start without a staging file and type certificates by hand.
2. Certificates — one line per certificate. Fix names and registry numbers, add or delete rows, move rows between certificates, reorder, merge or split certificates, and type each certificate number.
3. Checks — fix every error, read every warning.
4. Append — add to the master (with backup) or export a new .xlsx.

## Editing tips
• Double-click a name, or press F2, to fix it WORD BY WORD: click a word (it is selected for you) and retype it. A preview shows the real Arabic text. This is deliberate: Tk text boxes cannot place the caret or select text correctly in right-to-left text.
• Double-click a registry number or a certificate number to edit it in place. Enter saves, Esc cancels.
• Drag a certificate line up or down to reorder it. Drag rows onto another certificate to move them.
• Use the search box to find a name, registry number or certificate number in every certificate at once.
• Ctrl+Z / Ctrl+Y undo and redo every change. Your work is auto-saved as a draft and offered again if you load the same file later.
• Serial numbers follow the order of the list: reordering certificates renumbers the serials.

## Safety
Nothing is written until the checks have no errors. A temporary copy is verified first, a timestamped backup is kept next to the master, and “Undo last append” restores it. The app refuses to write if Excel has the master open or if the master changed after you loaded it.
"""

SHORTCUTS = """## Editing
Ctrl+Z            Undo the last change
Ctrl+Y            Redo
F2                Edit the selected row
Delete            Delete the selected rows (or certificate)
Alt+Up / Alt+Down Move the selected rows (or certificate) up / down
Ctrl+N            New certificate
Ctrl+F            Search

## Typing a value
Enter             Save the cell / apply the certificate number and go to the next one
Esc               Cancel editing

## General
Ctrl+L            Load files
F1                Open this guide
"""
