import pytest
from openpyxl import load_workbook

from certledger.errors import AppendError, PlanError
from certledger.workflow import Workflow

from conftest import make_staging


def loaded(master, staging):
    wf = Workflow()
    wf.load_master(master)
    wf.load_staging(staging)
    return wf


def test_not_ready_raises():
    with pytest.raises(PlanError):
        Workflow().build_plan()
    with pytest.raises(PlanError):
        Workflow().run_checks()


def test_missing_cert_blocks_append(master, staging):
    wf = loaded(master, staging)
    issues = wf.run_checks()
    assert wf.has_errors() and any(i.code == "MISSING_CERT" for i in issues)
    with pytest.raises(AppendError):
        wf.append()


def test_full_flow_merge_set_cert_append_undo(master, staging):
    wf = loaded(master, staging)
    assert len(wf.groups) == 2
    wf.merge_with_next(0)
    assert len(wf.groups) == 1 and len(wf.group_rows(0)) == 3
    wf.set_cert(0, "١٧٧٢٧٣")  # Arabic-Indic digits are accepted
    assert wf.groups[0].cert_number == 177273
    wf.run_checks()
    assert not wf.has_errors()
    res = wf.append()
    assert res.rows_added == 3 and res.last_serial == 3
    assert wf.info.last_serial == 3 and wf.info.last_cert == 177273  # master re-read
    assert wf.blocks == []

    wf.undo()
    assert wf.info.last_serial == 2
    ws = load_workbook(master)["ورقة1"]
    assert ws.max_row == 18 or ws.cell(19, 1).value is None


def test_same_staging_file_twice_is_flagged(master, staging):
    wf = loaded(master, staging)
    wf.merge_with_next(0)
    wf.set_cert(0, "177273")
    wf.append()
    wf2 = loaded(master, staging)
    wf2.merge_with_next(0)
    wf2.set_cert(0, "177274")
    codes = {i.code for i in wf2.run_checks()}
    assert "SOURCE_ALREADY_APPENDED" in codes


def test_set_cert_validation(master, staging):
    wf = loaded(master, staging)
    with pytest.raises(ValueError):
        wf.set_cert(0, "12x")
    wf.set_cert(0, "")
    assert wf.groups[0].cert_number is None


def test_hints_prefill_and_merge(master, tmp_path):
    p = make_staging(tmp_path / "h.xlsx", [[("شركة أ ب", 11)], [("شركة ج د", 12)]], hints=[200001, 200001])
    wf = loaded(master, p)
    assert len(wf.groups) == 1 and wf.groups[0].cert_number == 200001
    wf.run_checks()
    assert not wf.has_errors()


def test_copy_output_keeps_state_for_master(master, staging, tmp_path):
    wf = loaded(master, staging)
    wf.merge_with_next(0)
    wf.set_cert(0, "177273")
    res = wf.append(output_path=tmp_path / "out.xlsx")
    assert not res.in_place and wf.info.last_serial == 2


def test_bulk_certs_and_suggest(master, tmp_path):
    p = make_staging(
        tmp_path / "big.xlsx",
        [[(f"شركة رقم {k} للتجارة", 5000 + k) for k in range(12)], [("شركة اخيرة للتجارة", 7001)]] * 2,
    )
    wf = loaded(master, p)
    assert wf.suggest_grouping() == 2  # two full pages (12 rows) continue; the short last page ends it
    # fewer groups than numbers -> clear message, nothing assigned
    with pytest.raises(ValueError):
        wf.set_certs_bulk("1 2 3")
    n = len(wf.groups)
    wf.set_certs_bulk(" ".join(str(300001 + i) for i in range(n)))
    assert [g.cert_number for g in wf.groups] == [300001 + i for i in range(n)]
    with pytest.raises(ValueError):
        wf.set_certs_bulk("abc")
