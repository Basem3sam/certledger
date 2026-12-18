from certledger.textutil import is_blank, normalize_name, parse_int_like, parse_reg, to_western_digits


def test_normalize_unifies_letter_variants_and_spaces():
    assert normalize_name("أحمد  إبراهيم") == normalize_name("احمد ابراهيم")
    assert normalize_name("مَدرسة") == "مدرسه"


def test_parse_reg():
    assert parse_reg(None) is None
    assert parse_reg("  ") is None
    assert parse_reg(123) == 123
    assert parse_reg(123.0) == 123
    assert parse_reg(" 123 ") == 123
    assert parse_reg("0123") == "0123"
    assert parse_reg("12a") == "12a"
    assert parse_reg(True) is None


def test_parse_int_like_accepts_eastern_digits():
    assert parse_int_like("١٧٧٢٧٢") == 177272
    assert parse_int_like("12.5") is None
    assert parse_int_like(12.0) == 12
    assert parse_int_like("abc") is None


def test_helpers():
    assert is_blank(None) and is_blank("  ") and not is_blank(0)
    assert to_western_digits("٠١٢٣") == "0123"
