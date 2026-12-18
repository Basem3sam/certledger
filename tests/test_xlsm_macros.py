import zipfile

from certledger.master_inspector import inspect_master
from certledger.workflow import Workflow

from conftest import make_master_xlsm, make_staging


def test_xlsm_macros_survive_append(tmp_path):
    m = make_master_xlsm(tmp_path / "2026.xlsm")
    s = make_staging(tmp_path / "s.xlsx", [[("شركة الريان للتجارة", 2001)]])
    assert inspect_master(m).has_vba

    wf = Workflow()
    wf.load_master(m)
    wf.load_staging(s)
    wf.set_cert(0, "300001")
    res = wf.append()

    assert res.rows_added == 1
    with zipfile.ZipFile(m) as z:
        assert "xl/vbaProject.bin" in z.namelist()
        assert z.read("xl/vbaProject.bin") == b"FAKE-VBA-PROJECT-BYTES"
    assert inspect_master(m).last_serial == 3
