"""Text normalisation (for COMPARISON only) and number parsing."""
from __future__ import annotations

import re
import unicodedata
from typing import Optional, Union

_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
_LETTER_MAP = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ى": "ي",
        "ة": "ه",
        "ؤ": "و",
        "ئ": "ي",
        "ـ": "",
    }
)


# Eastern Arabic-Indic (٠-٩) and Persian (۰-۹) digits -> Western digits.
_DIGIT_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def is_blank(value: object) -> bool:
    """True for None and for strings that are empty after stripping."""
    return value is None or str(value).strip() == ""


def to_western_digits(text: str) -> str:
    """Convert Arabic-Indic / Persian digits to 0-9 (used for typed numbers only)."""
    return text.translate(_DIGIT_MAP)


def normalize_name(text: object) -> str:
    """Return a comparison key: unified letter variants, no diacritics, single spaces."""
    s = unicodedata.normalize("NFKC", str(text))
    s = _DIACRITICS.sub("", s)
    s = s.translate(_LETTER_MAP)
    return re.sub(r"\s+", " ", s).strip()


def parse_reg(value: object) -> Optional[Union[int, str]]:
    """Registry number: int when it is a clean whole number, otherwise kept as text.

    - None / blank -> None
    - 123, 123.0, "123", " 123 " -> 123
    - "0123" -> "0123" (leading zero is preserved as text)
    - anything else -> stripped string (the validator will flag it)
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else str(value)
    s = str(value).strip()
    if s == "":
        return None
    if s.isascii() and s.isdigit():
        if len(s) > 1 and s.startswith("0"):
            return s
        return int(s)
    return s


def parse_int_like(value: object) -> Optional[int]:
    """Parse serial / certificate numbers. Returns None when not a whole number."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    s = to_western_digits(str(value).strip())
    if s.isascii() and s.isdigit():
        return int(s)
    return None
