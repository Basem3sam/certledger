import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from certledger.config import HEADERS
from certledger.errors import AppendError
from certledger.grouping import build_plan
from certledger.history import log_path_for, read_entries
from certledger.master_inspector import inspect_master
from certledger.models import Block, GroupSpec, Row
from certledger.writer import append_plan, undo_last

from conftest import make_master


def make_plan(info, certs=(300001, 300002)):
    b0 = Block(0, [Row("شركة الريان للتجارة", 2001, 5), Row("مؤسسة السلام الحديثة", 2002, 6)], 1)
    b1 = Block(1, [Row("شركة الندى للمقاولات", 2003, 9)], 1)
    return build_plan([b0, b1], [GroupSpec([0], certs[0]), GroupSpec([1], certs[1])], info.last_serial + 1)


def dump(path):
    ws = load_workbook(path)["ورقة1"]
    return [tuple(r) for r in ws.iter_rows(min_col=1, max_col=4, values_only=True)]


def test_in_place_append_preserves_old_rows_and_writes_new(master):
    info = inspect_master(master)
    before = dump(master)
    res = append_plan(make_plan(info), info)
    after = dump(master)

    assert after[: len(before)] == before
    assert res.in_place and res.backup_path.exists()
    assert res.first_row == info.next_header_row == 19
    new = after[18:]
    assert new[0] == tuple(HEADERS) and new[1] == (None,) * 4
    assert new[2] == ("شركة الريان للتجارة", 2001, 3, 300001)
    assert new[3] == ("مؤسسة السلام الحديثة", 2002, 3, 300001)  # serial/cert repeated on every row
    assert new[4] == (None,) * 4
    assert new[5] == tuple(HEADERS)
    assert new[7] == ("شركة الندى للمقاولات", 2003, 4, 300002)
    assert res.last_serial == 4 and res.rows_added == 3


def test_style_and_row_height_are_cloned(master):
    info = inspect_master(master)
    append_plan(make_plan(info), info)
    ws = load_workbook(master)["ورقة1"]
    assert ws.cell(19, 1).font.size == 20 and ws.cell(19, 1).font.bold
    assert ws.cell(19, 1).font.color.rgb == "FFFF0000"
    assert ws.cell(21, 4).font.bold and not ws.cell(21, 1).font.bold
    assert ws.row_dimensions[21].height == 30


def test_copy_mode_leaves_master_untouched(master, tmp_path):
    info = inspect_master(master)
    before = Path(master).read_bytes()
    out = tmp_path / "copy.xlsx"
    res = append_plan(make_plan(info), info, output_path=out)
    assert not res.in_place and res.backup_path is None
    assert Path(master).read_bytes() == before
    assert len(dump(out)) > len(dump(master))


def test_undo_restores_exact_bytes(master):
    info = inspect_master(master)
    before = Path(master).read_bytes()
    append_plan(make_plan(info), info)
    assert Path(master).read_bytes() != before
    undo_last(master)
    assert Path(master).read_bytes() == before
    kinds = [e["type"] for e in read_entries(log_path_for(master))]
    assert kinds == ["append", "undo"]
    with pytest.raises(AppendError):
        undo_last(master)  # nothing left to undo


def test_undo_refused_if_master_changed_afterwards(master):
    info = inspect_master(master)
    append_plan(make_plan(info), info)
    with open(master, "ab") as f:
        f.write(b"x")
    with pytest.raises(AppendError):
        undo_last(master)
    undo_last(master, force=True)


def test_refuses_plan_with_errors(master):
    info = inspect_master(master)
    plan = make_plan(info, certs=(300001, 300002))
    plan.groups[0].cert_number = None
    with pytest.raises(AppendError):
        append_plan(plan, info)


def test_refuses_when_excel_lock_file_exists(master):
    info = inspect_master(master)
    (Path(master).parent / f"~${Path(master).name}").write_text("")
    with pytest.raises(AppendError):
        append_plan(make_plan(info), info)


def test_refuses_when_master_changed_since_inspection(master):
    info = inspect_master(master)
    stale = info
    append_plan(make_plan(info), info, write_log=False)
    with pytest.raises(AppendError):
        append_plan(make_plan(stale, certs=(400001, 400002)), stale)


def test_no_temp_files_left_behind(master):
    info = inspect_master(master)
    append_plan(make_plan(info), info)
    leftovers = [p.name for p in Path(master).parent.iterdir() if "__tmp__" in p.name or "__undo__" in p.name]
    assert leftovers == []


def test_history_entry_contents(master):
    info = inspect_master(master)
    append_plan(make_plan(info), info, staging_path="s.xlsx", staging_sha="abc")
    (entry,) = read_entries(log_path_for(master))
    assert entry["type"] == "append" and entry["in_place"] is True
    assert entry["staging_sha256"] == "abc"
    assert entry["rows_added"] == 3
    assert entry["groups"][0] == {"serial": 3, "cert": 300001, "rows": 2}
    json.dumps(entry, ensure_ascii=False)
