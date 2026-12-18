"""All the explanatory text shown inside the app (kept apart from the layout code)."""
from __future__ import annotations

from ..explain import CODE_HELP

STEP_NAMES = ["Files", "Certificates", "Checks", "Save"]

WELCOME_TITLE = "Welcome to CertLedger"
WELCOME = (
    "CertLedger adds the data from your scanned PDFs to the master Excel file, safely.\n\n"
    "1  Files — choose the staging file (the 4-column Excel made from the PDFs) and the master file (2026.xlsm).\n\n"
    "2  Certificates — each certificate becomes one group in the master. Join PDF pages that belong to the "
    "same certificate, type each certificate number, and fix any name or registry number you see is wrong. "
    "You can add, delete, move and edit anything. Every change can be undone (Ctrl+Z).\n\n"
    "3  Checks — the app compares everything with the master and tells you what looks wrong, in plain words.\n\n"
    "4  Save — the master is only changed here. A backup is made first, the result is verified, and you can undo.\n\n"
    "Tip: hover over any button to see what it does. Open Help > How it works at any time."
)

PAGE_HELP = {
    0: (
        "Step 1 of 4 — Choose your two files",
        "Pick the staging file and the master workbook, then press Load. Nothing is changed yet.",
        "• Staging file: the Excel produced from the scanned PDFs (columns: name, registry number; "
        "an optional certificate number in column D).\n"
        "• Master workbook: your main file, for example 2026.xlsm. It is only modified in step 4, after a "
        "backup is made, and macros are kept.\n"
        "• The serial number  continues automatically from the last one in the master.",
    ),
    1: (
        "Step 2 of 4 — Arrange the certificates",
        "Left: one line per certificate. Right: its rows. Select a certificate, type its number, and fix "
        "anything that looks wrong.",
        "• Each line on the left becomes ONE group in the master. A certificate can span several PDF pages.\n"
        "• Suggest grouping joins pages automatically (a full page continues, a short page ends the certificate).\n"
        "• Type the certificate number under the list and press Enter; it jumps to the next certificate. "
        "Or use Paste numbers to fill them all at once.\n"
        "• Double-click a name or registry number to correct it. Enter saves and moves down, Tab moves right, Esc cancels.\n"
        "• The serial  always follows the order shown, so moving a certificate up or down renumbers it.\n"
        "• Red rows have errors, yellow ones have warnings. Everything can be undone with Ctrl+Z.",
    ),
    2: (
        "Step 3 of 4 — Read the checks",
        "The app compared your data with the master. Errors must be fixed; warnings are for you to review.",
        "• Error: saving is blocked until it is fixed.\n"
        "• Warning: something looks unusual (for example a registry number that already belongs to another name). "
        "It is often a scan mistake, but sometimes it is fine.\n"
        "• Note: information only.\n"
        "Select a line to read what it means and what to do. Double-click it (or press Go to row) to jump to that row.",
    ),
    3: (
        "Step 4 of 4 — Save",
        "This is the only step that writes a file. Choose where the result goes, then press the green button.",
        "• Append to the master: a timestamped backup is made first, the new file is verified, then it replaces "
        "the master. You can undo the last append here.\n"
        "• Export as new .xlsx: the master is not touched; you get a new file (macros are not included).\n"
        "Close the master in Excel before saving.",
    ),
}

SHORTCUTS = [
    ("Ctrl+Z / Ctrl+Y", "Undo / redo your last change in step 2"),
    ("Ctrl+F", "Search names, registry numbers and certificate numbers"),
    ("Enter / Shift+Enter", "In the search box: next / previous match"),
    ("Double-click or F2", "Edit the selected cell"),
    ("Enter / Tab / Esc", "While editing: save and go down / save and go right / cancel"),
    ("Insert", "Add a row (rows list)"),
    ("Delete", "Delete the selected rows (rows list)"),
    ("Alt+↑ / Alt+↓", "Move the selected rows or certificate up / down"),
    ("Ctrl+N", "Add a new certificate"),
    ("F8", "Jump to the next error or warning"),
    ("Ctrl+L", "Load the files (step 1)"),
    ("Ctrl + mouse wheel", "Make the text larger or smaller"),
    ("Right-click", "Menu with more actions on certificates and rows"),
]


def glossary_text() -> str:
    lines = []
    errors = ["EMPTY_NAME", "EMPTY_REG", "BAD_REG", "EMPTY_GROUP", "MISSING_CERT", "BAD_CERT", "PLAN_INVALID"]
    lines.append("ERRORS — saving is blocked until they are fixed\n")
    for code in errors:
        e = CODE_HELP[code]
        lines.append(f"• {e.title}\n    {e.meaning}\n    What to do: {e.action}\n")
    lines.append("\nWARNINGS AND NOTES — please review, saving is still possible\n")
    for code, e in CODE_HELP.items():
        if code in errors:
            continue
        lines.append(f"• {e.title}\n    {e.meaning}\n    What to do: {e.action}\n")
    return "\n".join(lines)
