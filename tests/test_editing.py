"""Editing layer of Workflow: rows, certificates, reorder, undo/redo, search, drafts, manual batches."""
import json

import pytest

from certledger.errors import PlanError
from certledger.workflow import Workflow

from conftest import make_staging

A, B, C, D = "واحد ا", "اثنان ب", "ثلاثة ج", "اربعة د"


def loaded(master, staging):
    wf = Workflow()
    wf.load_master(master)
    wf.load_staging(staging)
    return wf


def names(wf, i):
    return [r.name for r in wf.group_rows(i)]


@pytest.fixture
def four(master, tmp_path):
    """One certificate with four rows."""
    st = make_staging(tmp_path / "four.xlsx", [[(A, 1), (B, 2), (C, 3), (D, 4)]])
    return loaded(master, st)


# ---- rows -------------------------------------------------------------------
def test_update_row_name_and_registry(master, staging):
    wf = loaded(master, staging)
    assert wf.update_row(0, 0, name="  شركة الريان الجديدة  ") is True
    assert wf.group_rows(0)[0].name == "شركة الريان الجديدة"
    assert wf.update_row(0, 1, reg_text="٣٠٠٥") is True        # Arabic-Indic digits
    assert wf.group_rows(0)[1].reg == 3005
    assert wf.update_row(0, 1, reg_text="") is True
    assert wf.group_rows(0)[1].reg is None


def test_update_row_without_change_is_not_an_edit(master, staging):
    wf = loaded(master, staging)
    assert wf.update_row(0, 0, name=wf.group_rows(0)[0].name) is False
    assert wf.update_row(0, 0, reg_text="2001") is False
    assert not wf.can_undo_edit and not wf.dirty


def test_add_row_end_and_middle(master, staging):
    wf = loaded(master, staging)
    assert wf.add_row(0, "شركة جديدة للتجارة", "4000") == 2
    assert wf.add_row(0, "اسم في الوسط", "1", at=1) == 1
    assert names(wf, 0) == ["شركة الريان للتجارة", "اسم في الوسط", "مؤسسة السلام الحديثة", "شركة جديدة للتجارة"]
    assert wf.group_rows(0)[3].reg == 4000
    assert wf.group_rows(0)[3].staging_row == 0          # 0 = typed by hand


def test_delete_rows(master, staging):
    wf = loaded(master, staging)
    with pytest.raises(PlanError):
        wf.delete_rows(0, [5])
    assert wf.delete_rows(0, [0, 1]) == 2
    assert wf.group_rows(0) == []
    wf.set_cert(0, "500")
    wf.set_cert(1, "501")
    assert any(i.code == "EMPTY_GROUP" for i in wf.run_checks())


def test_shift_rows(four):
    wf = four
    assert wf.shift_rows(0, [0], -1) == [0] and not wf.can_undo_edit      # already at the top: no-op
    assert wf.shift_rows(0, [1], -1) == [0]
    assert names(wf, 0) == [B, A, C, D]
    assert wf.shift_rows(0, [0, 1], 99) == [2, 3]                         # to the very bottom
    assert names(wf, 0) == [C, D, B, A]


def test_move_row_inside_certificate(four):
    assert four.move_row(0, 0, 3) == 3
    assert names(four, 0) == [B, C, D, A]
    assert four.move_row(0, 3, 0) == 0
    assert names(four, 0) == [A, B, C, D]


def test_move_rows_between_certificates(master, staging):
    wf = loaded(master, staging)
    assert wf.move_rows(0, [0], 1) == 1
    assert names(wf, 0) == ["مؤسسة السلام الحديثة"]
    assert names(wf, 1) == ["شركة الندى للمقاولات", "شركة الريان للتجارة"]
    assert wf.move_rows(0, [0], 0) == 0                                   # same certificate: nothing to do


def test_sort_rows(master, tmp_path):
    st = make_staging(tmp_path / "s.xlsx", [[("شركة ياسمين", 1), ("شركة أمل", 2)]])
    wf = loaded(master, st)
    assert wf.sort_rows(0) is True
    assert names(wf, 0) == ["شركة أمل", "شركة ياسمين"]
    assert wf.sort_rows(0) is False


def test_replace_text(master, staging):
    wf = loaded(master, staging)
    assert wf.replace_text("شركة", "مؤسسة") == 2
    assert names(wf, 0)[0] == "مؤسسة الريان للتجارة"
    assert wf.replace_text("لا يوجد", "x") == 0
    with pytest.raises(ValueError):
        wf.replace_text("", "x")


# ---- certificates --------------------------------------------------------------
def test_shift_and_move_groups(master, staging):
    wf = loaded(master, staging)
    assert wf.shift_groups([1], -1) == [0]
    assert names(wf, 0) == ["شركة الندى للمقاولات"]
    wf.set_cert(0, "100")
    wf.set_cert(1, "101")
    plan = wf.build_plan()
    assert plan.groups[0].rows[0].name == "شركة الندى للمقاولات"
    assert plan.groups[0].serial == wf.info.last_serial + 1              # serials follow the order
    assert wf.move_group(0, 1) == 1
    assert names(wf, 1) == ["شركة الندى للمقاولات"]


def test_sort_groups_by_cert(master, staging):
    wf = loaded(master, staging)
    wf.set_cert(0, "300")
    wf.set_cert(1, "100")
    assert wf.sort_groups_by_cert() is True
    assert [g.cert_number for g in wf.groups] == [100, 300]
    assert wf.sort_groups_by_cert() is False


def test_add_and_delete_group_keeps_blocks_consistent(master, staging):
    wf = loaded(master, staging)
    with pytest.raises(ValueError):
        wf.add_group(cert_text="abc")
    pos = wf.add_group(cert_text="300009")
    assert pos == 2 and wf.groups[2].cert_number == 300009
    assert wf.group_pages(2) == []                                         # hand-made: no staging page
    wf.add_row(2, "شركة الشروق الجديدة", "9001")
    wf.delete_group(0)
    assert [b.index for b in wf.blocks] == [0, 1]
    wf.set_cert(0, "300001")
    plan = wf.build_plan()                                                 # still a valid plan
    assert len(plan.groups) == 2 and plan.groups[1].rows[0].name == "شركة الشروق الجديدة"


def test_split_at_row(master, staging):
    wf = loaded(master, staging)
    with pytest.raises(PlanError):
        wf.split_at_row(0, 0)
    assert wf.split_at_row(0, 1) == 1
    assert len(wf.groups) == 3
    assert names(wf, 0) == ["شركة الريان للتجارة"]
    assert names(wf, 1) == ["مؤسسة السلام الحديثة"]
    assert wf.groups[1].cert_number is None
    wf.build_plan()


# ---- undo / redo -----------------------------------------------------------------
def test_undo_redo(master, staging):
    wf = loaded(master, staging)
    wf.set_cert(0, "500")
    assert wf.undo_edit() and wf.groups[0].cert_number is None
    assert wf.redo_edit() and wf.groups[0].cert_number == 500
    wf.undo_edit()
    wf.set_cert(0, "501")                                                  # a new edit clears redo
    assert not wf.can_redo_edit
    assert not Workflow().undo_edit()


def test_undo_restores_structure(master, staging):
    wf = loaded(master, staging)
    wf.delete_group(0)
    assert len(wf.groups) == 1
    assert wf.undo_edit()
    assert len(wf.groups) == 2 and names(wf, 0)[0] == "شركة الريان للتجارة"
    wf.build_plan()


# ---- search ------------------------------------------------------------------------
def test_matching_groups(master, staging):
    wf = loaded(master, staging)
    assert wf.matching_groups("الريان") == {0: {0}}
    assert wf.matching_groups("2003") == {1: {0}}
    wf.set_cert(1, "300500")
    assert wf.matching_groups("3005") == {1: {0}}
    assert wf.matching_groups("غير موجود") == {}


# ---- drafts -------------------------------------------------------------------------
def test_draft_roundtrip_and_bad_drafts(master, staging):
    wf = loaded(master, staging)
    wf.update_row(0, 0, name="شركة جديدة جدا")
    wf.add_group()
    draft = json.loads(json.dumps(wf.draft_dict(), ensure_ascii=False))

    wf2 = loaded(master, staging)
    wf2.apply_draft(draft)
    assert len(wf2.groups) == 3 and names(wf2, 0)[0] == "شركة جديدة جدا" and wf2.dirty

    before = names(wf2, 0)
    for bad in ({}, {"blocks": [{"rows": []}], "groups": [{"blocks": [0, 1], "cert": None}]}):
        with pytest.raises(ValueError):
            wf2.apply_draft(bad)
    assert names(wf2, 0) == before                                         # a failed apply changes nothing


# ---- a batch typed completely by hand ------------------------------------------------
def test_manual_batch_append(master):
    wf = Workflow()
    with pytest.raises(PlanError):
        wf.start_manual_batch()                                            # master not loaded yet
    wf.load_master(master)
    wf.start_manual_batch()
    assert not wf.ready
    wf.add_group(cert_text="300001")
    assert wf.ready
    wf.add_row(0, "شركة الشروق الجديدة", "9001")
    wf.add_row(0, "مؤسسة الإشراق الحديثة", "٩٠٠٢")
    wf.run_checks()
    assert not wf.has_errors()
    res = wf.append()
    assert res.groups_added == 1 and res.rows_added == 2
    assert wf.info.last_serial == 3 and wf.info.last_cert == 300001
    assert wf.blocks == [] and not wf.can_undo_edit
