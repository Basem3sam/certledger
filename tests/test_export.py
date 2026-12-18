import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from certledger.cli import main
from certledger.errors import AppendError
from certledger.files import resolve_export_path
from certledger.workflow import Workflow

from conftest import make_master_xlsm, make_staging


def loaded(master, staging):
    wf = Workflow()
    wf.load_master(master)
    wf.load_staging(staging)
    wf.merge_with_next(0)
    wf.set_cert(0, "300001")
    return wf


def test_default_location_is_next_to_master(master, staging):
    res = loaded(master, staging).export_xlsx()
    out = Path(res.output_path)
    assert out.parent == Path(master).parent / "certledger_exports"
    assert out.suffix == ".xlsx" and out.name.startswith("master_export_")
    assert out.exists()


def test_master_untouched_and_no_backup(master, staging):
    before = Path(master).read_bytes()
    res = loaded(master, staging).export_xlsx()
    assert Path(master).read_bytes() == before
    assert res.backup_path is None and not res.in_place
    ws = load_workbook(res.output_path)["ورقة1"]
    assert ws.cell(19, 1).value == "الاسم"
    assert ws.cell(21, 4).value == 300001


def test_custom_folder_and_file(master, staging, tmp_path):
    res = loaded(master, staging).export_xlsx(tmp_path / "my_out")
    assert Path(res.output_path).parent == tmp_path / "my_out"
    res2 = loaded(master, staging).export_xlsx(tmp_path / "exact" / "final.xlsx")
    assert Path(res2.output_path) == tmp_path / "exact" / "final.xlsx"


def test_resolve_forces_xlsx_extension(tmp_path):
    assert resolve_export_path(tmp_path / "m.xlsm", tmp_path / "x.xlsm").suffix == ".xlsx"


def test_xlsm_master_exports_to_clean_xlsx(tmp_path):
    m = make_master_xlsm(tmp_path / "2026.xlsm")
    s = make_staging(tmp_path / "s.xlsx", [[("شركة الريان للتجارة", 2001)]])
    wf = Workflow()
    wf.load_master(m)
    wf.load_staging(s)
    wf.set_cert(0, "300001")
    res = wf.export_xlsx()
    with zipfile.ZipFile(res.output_path) as z:
        assert "xl/vbaProject.bin" not in z.namelist()
        assert "macroEnabled" not in z.read("[Content_Types].xml").decode()
    assert load_workbook(res.output_path)["ورقة1"].cell(19, 1).value == "الاسم"
    with zipfile.ZipFile(m) as z:  # original keeps its macros
        assert "xl/vbaProject.bin" in z.namelist()


def test_xlsm_output_requires_xlsm_master(master, staging, tmp_path):
    wf = loaded(master, staging)
    with pytest.raises(AppendError):
        wf.append(output_path=tmp_path / "out.xlsm")


def test_cli_export(master, staging, tmp_path, capsys):
    base = ["append", "--staging", str(staging), "--master", str(master), "--certs", "300001,300002"]
    assert main([*base, "--export-xlsx", str(tmp_path / "exp")]) == 0
    assert "Saved:" in capsys.readouterr().out
    assert list((tmp_path / "exp").glob("*.xlsx"))
