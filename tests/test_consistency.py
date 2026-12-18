from certledger.consistency import cross_check, detect_reappend
from certledger.master_inspector import inspect_master
from certledger.grouping import build_plan
from certledger.models import Block, GroupSpec, Row

from conftest import NAMES


def plan_for(info, rows):
    block = Block(0, [Row(n, r, 10 + i) for i, (n, r) in enumerate(rows)], 1)
    return build_plan([block], [GroupSpec([0], 200001)], info.last_serial + 1)


def codes(issues):
    return {i.code for i in issues}


def test_spelling_difference(master):
    info = inspect_master(master)
    plan = plan_for(info, [("شركة النور للتجاره الدوليه", 1001)])
    assert "REG_NAME_SPELLING" in codes(cross_check(plan, info))


def test_completely_different_name_for_known_registry(master):
    info = inspect_master(master)
    plan = plan_for(info, [("مكتب القمر للسياحة", 1001)])
    assert "REG_NAME_DIFFERENT" in codes(cross_check(plan, info))


def test_known_name_new_registry(master):
    info = inspect_master(master)
    plan = plan_for(info, [(NAMES[0][0], 99999)])
    assert "NAME_REG_DIFFERENT" in codes(cross_check(plan, info))


def test_same_pair_is_silent_and_duplicates_in_batch_are_info(master):
    info = inspect_master(master)
    plan = plan_for(info, [(NAMES[0][0], NAMES[0][1]), ("شركة جديدة تماما", 5), ("شركة جديدة تماما", 5)])
    issues = cross_check(plan, info)
    assert codes(issues) == {"DUP_IN_BATCH"}
    assert issues[0].severity == "info"


def test_reappend_detected(master):
    info = inspect_master(master)
    plan = plan_for(info, [NAMES[0], NAMES[1], NAMES[2]])
    assert detect_reappend(plan, info)
    assert "REAPPEND_SUSPECTED" in codes(cross_check(plan, info))


def test_single_row_is_not_probed(master):
    info = inspect_master(master)
    assert detect_reappend(plan_for(info, [NAMES[0]]), info) == []
