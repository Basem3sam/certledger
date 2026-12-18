import pytest

from certledger.errors import PlanError
from certledger.grouping import auto_group, build_plan, merge_with_next, split_group
from certledger.master_inspector import inspect_master
from certledger.models import Block, ERROR, GroupSpec, Row, WARNING
from certledger.validation import validate_blocks, validate_plan


def blk(i, names, hint=None):
    rows = [Row(n, r, 10 + k) for k, (n, r) in enumerate(names)]
    return Block(index=i, rows=rows, header_row=1, cert_hint=hint)


def codes(issues):
    return {i.code for i in issues}


def test_auto_group_merges_same_hint():
    blocks = [blk(0, [("أ ب", 1)], 177273), blk(1, [("ج د", 2)], 177273), blk(2, [("هـ و", 3)], None)]
    groups = auto_group(blocks)
    assert [g.block_indices for g in groups] == [[0, 1], [2]]
    assert groups[0].cert_number == 177273


def test_merge_and_split_roundtrip():
    groups = [GroupSpec([0], 111), GroupSpec([1], None), GroupSpec([2], 333)]
    merged = merge_with_next(groups, 0)
    assert merged[0].block_indices == [0, 1] and len(merged) == 2
    split = split_group(merged, 0, 1)
    assert [g.block_indices for g in split] == [[0], [1], [2]]
    assert split[1].cert_number is None
    assert groups[0].block_indices == [0]  # input untouched


def test_merge_last_group_fails():
    with pytest.raises(PlanError):
        merge_with_next([GroupSpec([0])], 0)


def test_split_bounds():
    with pytest.raises(PlanError):
        split_group([GroupSpec([0, 1])], 0, 2)
    with pytest.raises(PlanError):
        split_group([GroupSpec([0, 1])], 5, 1)


def test_build_plan_assigns_serials():
    blocks = [blk(0, [("أ ب", 1)]), blk(1, [("ج د", 2)])]
    plan = build_plan(blocks, [GroupSpec([0], 100001), GroupSpec([1], 100002)], start_serial=117)
    assert [g.serial for g in plan.groups] == [117, 118]
    assert plan.total_rows == 2


def test_build_plan_requires_every_block_once():
    blocks = [blk(0, [("أ ب", 1)]), blk(1, [("ج د", 2)])]
    with pytest.raises(PlanError):
        build_plan(blocks, [GroupSpec([0], 1)], 1)
    with pytest.raises(PlanError):
        build_plan(blocks, [GroupSpec([0, 0, 1], 1)], 1)


def test_validate_blocks_catalogue():
    block = blk(
        0,
        [
            ("", 1),
            ("اسم واحد", None),
            ("Latin name", 5),
            ("شركة 5 الجديدة", -3),
            ("شركة  مزدوجة", 7),
            ("كلمة", "0123"),
            ("شركة جيدة #", "abc"),
        ],
    )
    c = codes(validate_blocks([block]))
    assert {"EMPTY_NAME", "EMPTY_REG", "NAME_HAS_LATIN", "NAME_HAS_DIGIT", "BAD_REG",
            "NAME_DOUBLE_SPACE", "NAME_ONE_WORD", "LEADING_ZERO_REG", "NAME_ODD_CHAR"} <= c


def test_clean_block_has_no_issues():
    assert validate_blocks([blk(0, [("شركة النور", 55)])]) == []


def test_validate_plan(master):
    info = inspect_master(master)
    blocks = [blk(i, [("شركة جيدة", i + 1)]) for i in range(5)]
    specs = [
        GroupSpec([0], None),        # MISSING_CERT
        GroupSpec([1], 0),           # BAD_CERT
        GroupSpec([2], 123456789),   # CERT_ODD_LENGTH (too long)
        GroupSpec([3], 177271),      # CERT_IN_TARGET
        GroupSpec([4], 177271),      # duplicate in plan as well
    ]
    plan = build_plan(blocks, specs, info.last_serial + 1)
    issues = validate_plan(plan, info)
    c = codes(issues)
    assert {"MISSING_CERT", "BAD_CERT", "CERT_ODD_LENGTH", "CERT_IN_TARGET", "CERT_DUPLICATE_IN_PLAN"} <= c
    severities = {i.code: i.severity for i in issues}
    assert severities["MISSING_CERT"] == ERROR
    assert severities["CERT_IN_TARGET"] == WARNING


def sized(i, n):
    return blk(i, [(f"اسم رقم {k}", 1000 + k) for k in range(n)])


def test_detect_capacity_needs_repetition():
    from certledger.grouping import detect_page_capacity

    assert detect_page_capacity([sized(0, 37), sized(1, 4), sized(2, 37)]) == 37
    assert detect_page_capacity([sized(0, 37), sized(1, 4)]) is None  # one-off big page
    assert detect_page_capacity([sized(0, 5), sized(1, 5)]) is None   # too small to be a page limit


def test_suggest_groups_full_page_continues_short_page_ends():
    from certledger.grouping import suggest_groups

    blocks = [sized(i, n) for i, n in enumerate([37, 4, 37, 37, 32, 37, 29, 28, 22])]
    groups = suggest_groups(blocks)
    assert [g.block_indices for g in groups] == [[0, 1], [2, 3, 4], [5, 6], [7], [8]]
    # explicit capacity overrides detection
    g2 = suggest_groups(blocks, capacity=32)
    assert [g.block_indices for g in g2] == [[0, 1], [2, 3, 4, 5, 6], [7], [8]]


def test_suggest_groups_respects_hints():
    from certledger.grouping import suggest_groups

    blocks = [sized(0, 37), sized(1, 37), sized(2, 5)]
    blocks[1].cert_hint = 555
    groups = suggest_groups(blocks)
    assert [g.block_indices for g in groups] == [[0], [1], [2]]  # a hinted page is never absorbed
    assert groups[1].cert_number == 555
