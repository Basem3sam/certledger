"""Shared constants. Layout facts come from the real 2026.xlsm (see docs/DESIGN.md)."""

# Header texts, exactly as they appear in both the staging file and the master.
HEADERS = ("الاسم", "رقم السجل التجاري", "الترتيب", "رقم الشهاده")

COL_NAME, COL_REG, COL_SERIAL, COL_CERT = 1, 2, 3, 4

DEFAULT_ROW_HEIGHT = 30

# Certificate numbers outside this digit range only produce a warning (1 digit is allowed).
CERT_MIN_DIGITS = 1
CERT_MAX_DIGITS = 7

# Cross-check tuning.
SPELLING_RATIO = 0.75   # >= : "same name, spelled differently"
REAPPEND_PROBE = 5      # how many leading rows are compared to detect a re-append

HISTORY_FILENAME = "certledger_history.jsonl"
BACKUP_DIRNAME = "certledger_backups"
EXPORT_DIRNAME = "certledger_exports"   # default folder for "Export as .xlsx"
