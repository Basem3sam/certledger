"""Stage 1: read the staging workbook (the file produced from the PDFs)."""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from openpyxl import load_workbook

from .config import HEADERS
from .errors import StagingError
from .models import Block, Row
from .textutil import is_blank, parse_int_like, parse_reg


def read_staging(path, sheet: Optional[str] = None) -> List[Block]:
    """Return the staging file as a list of blocks (one per header-led group).

    Layout expected: header row, blank row, data rows, blank row, header row, ...
    Column D may carry an optional certificate-number hint.
    """
    p = Path(path)
    if not p.exists():
        raise StagingError(f"Staging file not found: {p}")
    try:
        wb = load_workbook(p, data_only=True, read_only=True)
    except Exception as exc:  # openpyxl raises many different types
        raise StagingError(f"Cannot open staging file: {exc}") from exc

    try:
        if sheet is not None:
            if sheet not in wb.sheetnames:
                raise StagingError(f"Sheet '{sheet}' not found in staging file.")
            ws = wb[sheet]
        else:
            ws = wb.worksheets[0]

        raw_blocks: List[Block] = []
        current: Optional[Block] = None

        for row_idx, cells in enumerate(
            ws.iter_rows(min_col=1, max_col=4, values_only=True), start=1
        ):
            a, b, _c, d = (list(cells) + [None] * 4)[:4]

            if isinstance(a, str) and a.strip() == HEADERS[0]:
                if current is not None and current.rows:
                    raw_blocks.append(current)
                current = Block(index=-1, rows=[], header_row=row_idx)
                continue

            if is_blank(a) and is_blank(b):
                continue

            if current is None:
                current = Block(index=-1, rows=[], header_row=None)

            name = "" if a is None else str(a).strip()
            current.rows.append(Row(name=name, reg=parse_reg(b), staging_row=row_idx))
            if current.cert_hint is None:
                current.cert_hint = parse_int_like(d)

        if current is not None and current.rows:
            raw_blocks.append(current)
    finally:
        wb.close()

    if not raw_blocks:
        raise StagingError("No data rows found in the staging file.")

    for i, block in enumerate(raw_blocks):
        block.index = i
    return raw_blocks
