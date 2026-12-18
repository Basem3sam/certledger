"""Stage 5: write the plan into the master safely, verify it, and support undo."""
from __future__ import annotations

import os
import shutil
import zipfile
from copy import copy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from openpyxl import load_workbook

from .config import DEFAULT_ROW_HEIGHT, HEADERS
from .errors import AppendError
from .files import is_open_in_excel, make_backup, sha256_file
from .history import append_entry, last_active_append, log_path_for, new_entry_id
from .models import ERROR, Plan, MasterInfo
from .master_inspector import inspect_master
from .validation import validate_plan


@dataclass
class AppendResult:
    output_path: Path
    backup_path: Optional[Path]
    in_place: bool
    groups_added: int
    rows_added: int
    first_row: int
    last_row: int
    last_serial: int


def _clone_style(src, dst) -> None:
    dst.font = copy(src.font)
    dst.alignment = copy(src.alignment)
    dst.border = copy(src.border)
    dst.fill = copy(src.fill)
    dst.number_format = src.number_format
    dst.protection = copy(src.protection)


def _write_groups(ws, plan: Plan, info: MasterInfo) -> int:
    """Write all groups starting at info.next_header_row. Returns the last row used."""
    hdr_t = info.header_template_row
    dat_t = info.data_template_row
    height = ws.row_dimensions[dat_t].height or DEFAULT_ROW_HEIGHT
    hdr_height = ws.row_dimensions[hdr_t].height or height

    row = info.next_header_row
    for g in plan.groups:
        for col, text in enumerate(HEADERS, start=1):
            cell = ws.cell(row, col)
            cell.value = text
            _clone_style(ws.cell(hdr_t, col), cell)
        ws.row_dimensions[row].height = hdr_height
        row += 1

        ws.row_dimensions[row].height = height  # blank row under the header
        row += 1

        for r in g.rows:
            values = (r.name, r.reg, g.serial, g.cert_number)
            for col, value in enumerate(values, start=1):
                cell = ws.cell(row, col)
                cell.value = value
                _clone_style(ws.cell(dat_t, col), cell)
            ws.row_dimensions[row].height = height
            row += 1

        ws.row_dimensions[row].height = height  # blank row after the group
        row += 1
    return row - 1


def _expected_rows(plan: Plan) -> List[tuple]:
    blank = (None, None, None, None)
    out: List[tuple] = []
    for g in plan.groups:
        out.append(tuple(HEADERS))
        out.append(blank)
        for r in g.rows:
            out.append((r.name, r.reg, g.serial, g.cert_number))
        out.append(blank)
    return out


def _is_blank_row(row: tuple) -> bool:
    return all(v is None for v in row)


def _verify_saved(tmp: Path, info: MasterInfo, plan: Plan) -> List[str]:
    problems: List[str] = []

    if info.has_vba and tmp.suffix.lower() == ".xlsm":
        with zipfile.ZipFile(tmp) as z:
            if "xl/vbaProject.bin" not in z.namelist():
                problems.append("Macros (vbaProject.bin) are missing from the saved file.")

    wb = load_workbook(tmp, keep_vba=(tmp.suffix.lower() == ".xlsm"))
    try:
        ws = wb[info.sheet_name]
        rows = [tuple(r) for r in ws.iter_rows(min_col=1, max_col=4, values_only=True)]
    finally:
        wb.close()

    if rows[: info.last_used_row] != info.snapshot:
        problems.append("Existing rows in the master would have changed.")

    expected = _expected_rows(plan)
    start = info.next_header_row - 1  # zero-based index of the first new header
    # A trailing empty row (only a row height, no cell) is not returned by openpyxl,
    # so pad with blanks before comparing.
    needed = start + len(expected)
    if len(rows) < needed:
        rows = rows + [(None, None, None, None)] * (needed - len(rows))
    gap = rows[info.last_used_row : start]
    if any(not _is_blank_row(r) for r in gap):
        problems.append("Unexpected content between the old data and the new rows.")
    if rows[start : start + len(expected)] != expected:
        problems.append("The new rows do not match what was planned.")
    tail = rows[start + len(expected) :]
    if any(not _is_blank_row(r) for r in tail):
        problems.append("Unexpected content after the new rows.")
    return problems


def append_plan(
    plan: Plan,
    info: MasterInfo,
    staging_path=None,
    staging_sha: Optional[str] = None,
    output_path=None,
    backup_dir=None,
    write_log: bool = True,
) -> AppendResult:
    master = Path(info.path)

    if not plan.groups:
        raise AppendError("Nothing to append.")
    errors = [i for i in validate_plan(plan, info) if i.severity == ERROR]
    if errors:
        raise AppendError("The plan has errors: " + "; ".join(e.message for e in errors[:3]))

    in_place = output_path is None or Path(output_path).resolve() == master.resolve()
    final_path = master if in_place else Path(output_path)

    out_suffix = final_path.suffix.lower()
    if out_suffix not in (".xlsx", ".xlsm"):
        raise AppendError("The output file must be .xlsx or .xlsm.")
    if out_suffix == ".xlsm" and master.suffix.lower() != ".xlsm":
        raise AppendError("A .xlsm output needs a .xlsm master (macros cannot be created).")

    if in_place and is_open_in_excel(master):
        raise AppendError("The master file seems to be open in Excel. Close it and try again.")

    fresh = inspect_master(master, info.sheet_name)
    if fresh.last_used_row != info.last_used_row or fresh.snapshot != info.snapshot:
        raise AppendError("The master changed after it was loaded. Reload the files and try again.")

    # Exporting an .xlsm master as .xlsx intentionally drops the macros.
    keep_vba = master.suffix.lower() == ".xlsm" and out_suffix == ".xlsm"
    wb = load_workbook(master, keep_vba=keep_vba)
    tmp = final_path.with_name(final_path.stem + ".__tmp__" + final_path.suffix)
    try:
        ws = wb[info.sheet_name]
        last_row = _write_groups(ws, plan, info)
        wb.save(tmp)
    finally:
        wb.close()

    try:
        problems = _verify_saved(tmp, info, plan)
        if problems:
            raise AppendError("Verification failed, nothing was changed: " + " ".join(problems))

        backup: Optional[Path] = None
        if in_place:
            backup = make_backup(master, backup_dir)
        try:
            os.replace(tmp, final_path)
        except PermissionError as exc:
            if backup is not None and backup.exists():
                backup.unlink()
            raise AppendError(
                "Cannot write the file. Is it open in Excel? Close it and try again."
            ) from exc
    finally:
        if tmp.exists():
            tmp.unlink()

    result = AppendResult(
        output_path=final_path,
        backup_path=backup,
        in_place=in_place,
        groups_added=len(plan.groups),
        rows_added=plan.total_rows,
        first_row=info.next_header_row,
        last_row=last_row,
        last_serial=plan.groups[-1].serial,
    )

    if write_log:
        append_entry(
            log_path_for(master),
            {
                "id": new_entry_id(),
                "type": "append",
                "time": datetime.now().isoformat(timespec="seconds"),
                "master": str(master.resolve()),
                "output": str(final_path.resolve()),
                "in_place": in_place,
                "backup": str(backup) if backup else None,
                "staging": str(staging_path) if staging_path else None,
                "staging_sha256": staging_sha,
                "groups": [
                    {"serial": g.serial, "cert": g.cert_number, "rows": len(g.rows)}
                    for g in plan.groups
                ],
                "rows_added": plan.total_rows,
                "first_row": info.next_header_row,
                "last_row": last_row,
                "after_sha256": sha256_file(final_path),
            },
        )
    return result


def undo_last(master_path, force: bool = False) -> dict:
    """Restore the master from the backup made by the last in-place append."""
    master = Path(master_path)
    log = log_path_for(master)
    entry = last_active_append(log, master)
    if entry is None or not entry.get("backup"):
        raise AppendError("Nothing to undo for this master file.")

    backup = Path(entry["backup"])
    if not backup.exists():
        raise AppendError(f"The backup file is missing: {backup}")
    if is_open_in_excel(master):
        raise AppendError("The master file seems to be open in Excel. Close it and try again.")
    if not force and sha256_file(master) != entry.get("after_sha256"):
        raise AppendError(
            "The master was modified after the last append, so undo was refused. "
            "Use force only if you are sure."
        )

    tmp = master.with_name(master.stem + ".__undo__" + master.suffix)
    shutil.copy2(backup, tmp)
    try:
        os.replace(tmp, master)
    except PermissionError as exc:
        if tmp.exists():
            tmp.unlink()
        raise AppendError("Cannot write the file. Is it open in Excel?") from exc

    append_entry(
        log,
        {
            "id": new_entry_id(),
            "type": "undo",
            "undoes": entry["id"],
            "time": datetime.now().isoformat(timespec="seconds"),
            "master": str(master.resolve()),
        },
    )
    return entry
