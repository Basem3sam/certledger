import pytest

from certledger.errors import MasterError
from certledger.master_inspector import inspect_master

from conftest import make_master


def test_inspect_layout(master):
    info = inspect_master(master)
    assert info.sheet_name == "ورقة1"
    assert info.group_count == 2
    assert info.last_serial == 2
    assert info.last_cert == 177272
    assert info.header_template_row == 13
    assert info.last_data_row == 17
    assert info.last_used_row == 17
    assert info.next_header_row == 19  # one blank row (18) between groups
    assert info.data_template_row == 17
    assert 177271 in info.certs and 177272 in info.certs
    assert len(info.pairs) == 6
    assert info.has_vba is False


def test_banner_year_is_not_treated_as_data(master):
    info = inspect_master(master)
    assert all(name != "2026" for name, _ in info.pairs)


def test_missing_file(tmp_path):
    with pytest.raises(MasterError):
        inspect_master(tmp_path / "nope.xlsx")


def test_wrong_extension(tmp_path):
    p = tmp_path / "m.csv"
    p.write_text("x")
    with pytest.raises(MasterError):
        inspect_master(p)


def test_empty_master_is_rejected(tmp_path):
    from openpyxl import Workbook

    p = tmp_path / "m.xlsx"
    Workbook().save(p)
    with pytest.raises(MasterError):
        inspect_master(p)


def test_unknown_sheet(master):
    with pytest.raises(MasterError):
        inspect_master(master, sheet="missing")
