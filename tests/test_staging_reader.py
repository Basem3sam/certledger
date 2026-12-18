import pytest

from certledger.errors import StagingError
from certledger.staging_reader import read_staging

from conftest import make_staging


def test_reads_blocks_and_rows(staging):
    blocks = read_staging(staging)
    assert [len(b.rows) for b in blocks] == [2, 1]
    assert blocks[0].rows[0].name == "شركة الريان للتجارة"
    assert blocks[0].rows[0].reg == 2001
    assert [b.index for b in blocks] == [0, 1]


def test_cert_hint_from_column_d(tmp_path):
    p = make_staging(tmp_path / "s.xlsx", [[("أ ب", 1)], [("ج د", 2)]], hints=[177273, None])
    blocks = read_staging(p)
    assert blocks[0].cert_hint == 177273
    assert blocks[1].cert_hint is None


def test_missing_file(tmp_path):
    with pytest.raises(StagingError):
        read_staging(tmp_path / "nope.xlsx")


def test_unknown_sheet(staging):
    with pytest.raises(StagingError):
        read_staging(staging, sheet="missing")


def test_empty_workbook(tmp_path):
    from openpyxl import Workbook

    p = tmp_path / "empty.xlsx"
    Workbook().save(p)
    with pytest.raises(StagingError):
        read_staging(p)
