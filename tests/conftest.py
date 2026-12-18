"""Shared fixtures: build small master / staging workbooks shaped like the real ones."""
from __future__ import annotations

import pytest
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment

from certledger.config import HEADERS

NAMES = [
    ("شركة النور للتجارة", 1001),
    ("مؤسسة الأمل الحديثة", 1002),
    ("شركة الفجر للمقاولات", 1003),
    ("مصنع الوادي للأغذية", 1004),
]


def make_master(path, groups=2, rows_per_group=3, xlsm=False):
    """Master layout: 6 banner rows, then [header, blank, rows..., blank] per group."""
    wb = Workbook()
    ws = wb.active
    ws.title = "ورقة1"
    ws.sheet_view.rightToLeft = True
    ws.merge_cells("A1:D1")
    ws.merge_cells("A2:D2")
    ws.merge_cells("A3:D6")
    ws["A3"] = 2026
    row = 7
    serial, cert = 0, 177270
    n = 0
    hdr_font = Font(name="Calibri", size=20, bold=True, color="FFFF0000")
    for _ in range(groups):
        serial += 1
        cert += 1
        for col, text in enumerate(HEADERS, start=1):
            c = ws.cell(row, col, text)
            c.font = hdr_font
            c.alignment = Alignment(horizontal="center")
        ws.row_dimensions[row].height = 30
        row += 2
        for _ in range(rows_per_group):
            name, reg = NAMES[n % len(NAMES)]
            n += 1
            for col, v in enumerate((name, reg, serial, cert), start=1):
                c = ws.cell(row, col, v)
                c.font = Font(name="Calibri", size=20, bold=(col == 4))
            ws.row_dimensions[row].height = 30
            row += 1
        row += 1
    wb.create_sheet("ورقة2")
    wb.save(path)
    return path


def make_staging(path, blocks, hints=None):
    """blocks: list of lists of (name, reg). hints: optional list of cert hints per block."""
    wb = Workbook()
    ws = wb.active
    row = 1
    for i, rows in enumerate(blocks):
        for col, text in enumerate(HEADERS, start=1):
            ws.cell(row, col, text)
        row += 2
        for n, (name, reg) in enumerate(rows):
            ws.cell(row, 1, name)
            ws.cell(row, 2, reg)
            if hints and hints[i] is not None and n == 0:
                ws.cell(row, 4, hints[i])
            row += 1
        row += 1
    wb.save(path)
    return path


@pytest.fixture
def master(tmp_path):
    return make_master(tmp_path / "master.xlsx")


@pytest.fixture
def staging(tmp_path):
    return make_staging(
        tmp_path / "staging.xlsx",
        [
            [("شركة الريان للتجارة", 2001), ("مؤسسة السلام الحديثة", 2002)],
            [("شركة الندى للمقاولات", 2003)],
        ],
    )


def make_master_xlsm(path):
    """Master with a (fake) vbaProject.bin injected, so macro preservation can be tested."""
    import re
    import shutil
    import zipfile

    plain = path.with_suffix(".plain.xlsx")
    make_master(plain)
    with zipfile.ZipFile(plain) as zin, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                s = data.decode("utf-8")
                s = s.replace(
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
                    "application/vnd.ms-excel.sheet.macroEnabled.main+xml",
                )
                s = s.replace(
                    "<Default ",
                    '<Default Extension="bin" ContentType="application/vnd.ms-office.vbaProject"/><Default ',
                    1,
                )
                data = s.encode("utf-8")
            elif item.filename == "xl/_rels/workbook.xml.rels":
                s = data.decode("utf-8")
                s = s.replace(
                    "</Relationships>",
                    '<Relationship Id="rIdVba" Type="http://schemas.microsoft.com/office/2006/relationships/vbaProject" '
                    'Target="vbaProject.bin"/></Relationships>',
                )
                data = s.encode("utf-8")
            zout.writestr(item, data)
        zout.writestr("xl/vbaProject.bin", b"FAKE-VBA-PROJECT-BYTES")
    plain.unlink()
    return path
