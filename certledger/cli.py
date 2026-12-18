"""Command-line interface (headless use, scripting, quick checks).

    python -m certledger gui
    python -m certledger check  --staging S.xlsx --master 2026.xlsm [--certs 177273,177274]
    python -m certledger append --staging S.xlsx --master 2026.xlsm [--certs ...] [--copy-to OUT.xlsm]
    python -m certledger append ... --export-xlsx [FOLDER_OR_FILE]
    python -m certledger undo   --master 2026.xlsm [--force]
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional, Sequence

from . import __version__
from .errors import CertLedgerError
from .models import ERROR, INFO, WARNING
from .workflow import Workflow


def _parse_certs(text: Optional[str]) -> Optional[List[str]]:
    if not text:
        return None
    return [t.strip() for t in text.split(",") if t.strip()]


def _load(args) -> Workflow:
    wf = Workflow()
    wf.load_master(args.master, args.master_sheet)
    wf.load_staging(args.staging, args.staging_sheet)
    if getattr(args, "suggest_groups", None) is not None:
        cap = args.suggest_groups or None
        wf.suggest_grouping(cap)
    certs = _parse_certs(getattr(args, "certs", None))
    if certs is not None:
        if len(certs) != len(wf.groups):
            raise CertLedgerError(
                f"--certs has {len(certs)} number(s) but there are {len(wf.groups)} certificate group(s). "
                "Use the GUI to merge/split pages, or give one number per group."
            )
        for i, c in enumerate(certs):
            wf.set_cert(i, c)
    return wf


def _print_issues(issues) -> None:
    for i in issues:
        where = f" [{i.where}]" if i.where else ""
        print(f"{i.severity.upper():7} {i.code}{where}: {i.message}")
    errors = sum(1 for i in issues if i.severity == ERROR)
    warns = sum(1 for i in issues if i.severity == WARNING)
    infos = sum(1 for i in issues if i.severity == INFO)
    print(f"-- {errors} error(s), {warns} warning(s), {infos} note(s)")


def cmd_check(args) -> int:
    wf = _load(args)
    issues = wf.run_checks()
    print(
        f"Master: {wf.info.group_count} groups, last serial {wf.info.last_serial}. "
        f"Staging: {len(wf.blocks)} page group(s) -> {len(wf.groups)} certificate group(s)."
    )
    _print_issues(issues)
    return 1 if wf.has_errors() else 0


def cmd_append(args) -> int:
    wf = _load(args)
    issues = wf.run_checks()
    _print_issues(issues)
    if wf.has_errors():
        print("Refusing to append: fix the errors first.", file=sys.stderr)
        return 1
    warns = sum(1 for i in issues if i.severity == WARNING)
    if warns and not args.allow_warnings:
        print("Warnings present: re-run with --allow-warnings to append anyway.", file=sys.stderr)
        return 2
    if args.export_xlsx is not None:
        result = wf.export_xlsx(None if args.export_xlsx == "" else args.export_xlsx)
    else:
        result = wf.append(output_path=args.copy_to)
    print(
        f"Appended {result.groups_added} group(s), {result.rows_added} rows "
        f"(rows {result.first_row}-{result.last_row}, last serial {result.last_serial})."
    )
    if result.backup_path:
        print(f"Backup: {result.backup_path}")
    print(f"Saved: {result.output_path}")
    return 0


def cmd_undo(args) -> int:
    from .writer import undo_last

    entry = undo_last(args.master, force=args.force)
    print(f"Undid append {entry.get('id')} ({entry.get('rows_added')} rows).")
    return 0


def cmd_gui(_args) -> int:
    from .gui.app import main as gui_main

    gui_main()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="certledger", description="Append certificate data to the master workbook.")
    p.add_argument("--version", action="version", version=f"certledger {__version__}")
    sub = p.add_subparsers(dest="command")

    def common(sp):
        sp.add_argument("--staging", required=True, help="Staging workbook (.xlsx/.xlsm)")
        sp.add_argument("--master", required=True, help="Master workbook (.xlsx/.xlsm)")
        sp.add_argument("--staging-sheet", default=None)
        sp.add_argument("--master-sheet", default=None)
        sp.add_argument("--suggest-groups", nargs="?", const=0, type=int, default=None, metavar="ROWS_PER_PAGE",
                        help="Group pages into certificates by page fullness (full page continues, short page ends). "
                             "Optional value = rows per full page; default is detected from the file")
        sp.add_argument("--certs", default=None,
                        help="Comma-separated certificate numbers, one per certificate group, in order")

    sp = sub.add_parser("check", help="Run all checks without writing anything")
    common(sp)
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("append", help="Append the staging data to the master")
    common(sp)
    sp.add_argument("--copy-to", default=None, help="Write to this new file instead of changing the master")
    sp.add_argument("--export-xlsx", nargs="?", const="", default=None, metavar="FOLDER_OR_FILE",
                    help="Export to a new macro-free .xlsx instead of changing the master. "
                         "Without a value: <master folder>/certledger_exports/")
    sp.add_argument("--allow-warnings", action="store_true", help="Append even if there are warnings")
    sp.set_defaults(func=cmd_append)

    sp = sub.add_parser("undo", help="Restore the master from the backup of the last append")
    sp.add_argument("--master", required=True)
    sp.add_argument("--force", action="store_true", help="Undo even if the master was modified since")
    sp.set_defaults(func=cmd_undo)

    sp = sub.add_parser("gui", help="Open the desktop application (default)")
    sp.set_defaults(func=cmd_gui)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func", cmd_gui)
    try:
        return func(args)
    except CertLedgerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
