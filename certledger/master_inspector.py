"""Stage 2: inspect the master workbook (2026.xlsm) and learn where/how to append."""
from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Optional

from openpyxl import load_workbook

from .config import HEADERS
from .errors import MasterError
from .models import MasterInfo
from .textutil import is_blank, parse_int_like, parse_reg

SUPPORTED_SUFFIXES = (".xlsx", ".xlsm")


def _is_header(value: object) -> bool:
    return isinstance(value, str) and value.strip() == HEADERS[0]


def inspect_master(path, sheet: Optional[str] = None) -> MasterInfo:
    p = Path(path)
    if not p.exists():
        raise MasterError(f"Master file not found: {p}")
    suffix = p.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise MasterError("Master file must be .xlsx or .xlsm")

    has_vba = False
    if suffix == ".xlsm":
        try:
            with zipfile.ZipFile(p) as z:
                has_vba = "xl/vbaProject.bin" in z.namelist()
        except zipfile.BadZipFile as exc:
            raise MasterError(f"Master file is not a valid workbook: {exc}") from exc

    try:
        wb = load_workbook(p, keep_vba=(suffix == ".xlsm"))
    except Exception as exc:
        raise MasterError(f"Cannot open master file: {exc}") from exc

    try:
        if sheet is not None:
            if sheet not in wb.sheetnames:
                raise MasterError(f"Sheet '{sheet}' not found in master file.")
            ws = wb[sheet]
        else:
            ws = wb.worksheets[0]

        snapshot = []
        pairs = []
        certs = set()
        header_rows = []
        last_used = 0
        last_data = 0
        last_serial = None
        last_cert = None

        for r, vals in enumerate(ws.iter_rows(min_col=1, max_col=4, values_only=True), start=1):
            a, b, c, d = (list(vals) + [None] * 4)[:4]
            row = (a, b, c, d)
            snapshot.append(row)
            if any(not is_blank(v) for v in row):
                last_used = r

            if _is_header(a):
                header_rows.append(r)
                continue

            if not is_blank(a) and b is not None:
                last_data = r
                pairs.append((str(a).strip(), parse_reg(b)))
                serial = parse_int_like(c)
                cert = parse_int_like(d)
                if serial is not None:
                    last_serial = serial
                if cert is not None:
                    last_cert = cert
                    certs.add(cert)

        sheet_name = ws.title
    finally:
        wb.close()

    if last_data == 0:
        raise MasterError("The master has no existing data rows to copy the style from.")
    if not header_rows:
        raise MasterError("The master has no header row to copy the style from.")

    return MasterInfo(
        path=p,
        sheet_name=sheet_name,
        last_used_row=last_used,
        last_data_row=last_data,
        next_header_row=last_used + 2,
        last_serial=last_serial if last_serial is not None else 0,
        last_cert=last_cert,
        header_template_row=header_rows[-1],
        data_template_row=last_data,
        group_count=len(header_rows),
        has_vba=has_vba,
        pairs=pairs,
        certs=certs,
        snapshot=snapshot[:last_used],
    )
