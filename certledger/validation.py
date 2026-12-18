"""Stage 3: format checks on staging rows and on the plan."""
from __future__ import annotations

import re
from typing import List, Optional, Sequence

from .config import CERT_MAX_DIGITS, CERT_MIN_DIGITS
from .models import ERROR, INFO, WARNING, Block, Issue, MasterInfo, Plan, Row, row_where

_LATIN = re.compile(r"[A-Za-z]")
_ALLOWED_PUNCT = set(" -/().،_")


def _odd_chars(name: str) -> List[str]:
    odd = set()
    for ch in name:
        if "\u0621" <= ch <= "\u064A":
            continue
        if ch in _ALLOWED_PUNCT or ch.isdigit():
            continue
        if ch.isascii() and ch.isalpha():
            continue  # reported separately as NAME_HAS_LATIN
        odd.add(ch)
    return sorted(odd)


def validate_row(r: Row, where: str, group: Optional[int] = None, row: Optional[int] = None) -> List[Issue]:
    """Format checks for one row (name + registry number)."""
    issues: List[Issue] = []

    def add(severity: str, code: str, message: str, short: Optional[str] = None, name_value: str = "") -> None:
        extra = (("Name", name_value),) if name_value else ()
        issues.append(Issue(severity, code, message, where, group, row, short, extra))

    name = r.name
    if not name:
        add(ERROR, "EMPTY_NAME", "Name is empty.")
    else:
        if _LATIN.search(name):
            add(WARNING, "NAME_HAS_LATIN", f"Latin letters in name: {name}", "Latin letters in the name", name)
        if any(ch.isdigit() for ch in name):
            add(WARNING, "NAME_HAS_DIGIT", f"Digits in name: {name}", "Digits in the name", name)
        odd = _odd_chars(name)
        if odd:
            add(WARNING, "NAME_ODD_CHAR", f"Unexpected characters {''.join(odd)} in: {name}",
                f"Unexpected characters: {' '.join(odd)}", name)
        if len(name.split()) < 2:
            add(WARNING, "NAME_ONE_WORD", f"Only one word: {name}", "Only one word in the name", name)
        if "  " in name:
            add(INFO, "NAME_DOUBLE_SPACE", f"Double space in: {name}", "Double space in the name", name)

    reg = r.reg
    if reg is None:
        add(ERROR, "EMPTY_REG", "Registry number is empty.")
    elif isinstance(reg, int):
        if reg <= 0:
            add(ERROR, "BAD_REG", f"Registry number must be positive: {reg}")
    else:
        text = str(reg)
        if text.isascii() and text.isdigit():
            add(WARNING, "LEADING_ZERO_REG", f"Leading zero kept as text: {text}")
        else:
            add(ERROR, "BAD_REG", f"Registry number is not a whole number: {text}")
    return issues


def validate_blocks(blocks: Sequence[Block]) -> List[Issue]:
    issues: List[Issue] = []
    for b in blocks:
        for r in b.rows:
            where = f"page-group {b.index + 1}, staging row {r.staging_row}"
            issues.extend(validate_row(r, where))
    return issues


def validate_plan_rows(plan: Plan) -> List[Issue]:
    """Format checks on the rows exactly as they will be written (after the user's edits)."""
    issues: List[Issue] = []
    for gi, g in enumerate(plan.groups):
        for ri, r in enumerate(g.rows):
            issues.extend(validate_row(r, row_where(g.serial, ri, r), gi, ri))
    return issues


def validate_plan(plan: Plan, info: MasterInfo) -> List[Issue]:
    issues: List[Issue] = []
    seen = {}
    for gi, g in enumerate(plan.groups):
        where = f"certificate group {g.serial}"
        if not g.rows:
            issues.append(Issue(ERROR, "EMPTY_GROUP", "Certificate group has no rows.", where, gi))

        c = g.cert_number
        if c is None:
            issues.append(Issue(ERROR, "MISSING_CERT", "Certificate number is missing.", where, gi))
            continue
        if c <= 0:
            issues.append(Issue(ERROR, "BAD_CERT", f"Certificate number must be positive: {c}", where, gi))
            continue

        digits = len(str(c))
        if digits < CERT_MIN_DIGITS or digits > CERT_MAX_DIGITS:
            issues.append(
                Issue(
                    WARNING,
                    "CERT_ODD_LENGTH",
                    f"Certificate {c} has {digits} digits (expected {CERT_MIN_DIGITS}-{CERT_MAX_DIGITS}).",
                    where,
                    gi,
                )
            )
        if c in info.certs:
            issues.append(Issue(WARNING, "CERT_IN_TARGET", f"Certificate {c} already exists in the master.", where, gi))
        if c in seen:
            issues.append(
                Issue(
                    WARNING,
                    "CERT_DUPLICATE_IN_PLAN",
                    f"Certificate {c} is also used by group {seen[c]} (forgot to merge pages?).",
                    where,
                    gi,
                )
            )
        seen[c] = g.serial
    return issues
