"""Stage 3: group staging blocks into certificates and assign serials."""
from __future__ import annotations

from typing import List, Optional, Sequence

from .errors import PlanError
from .models import Block, CertGroup, GroupSpec, Plan


def _copy(groups: Sequence[GroupSpec]) -> List[GroupSpec]:
    return [
        GroupSpec(list(g.block_indices), g.cert_number, None if g.rows is None else list(g.rows))
        for g in groups
    ]


def auto_group(blocks: Sequence[Block]) -> List[GroupSpec]:
    """One group per block; consecutive blocks with the same non-empty hint are merged."""
    groups: List[GroupSpec] = []
    for b in blocks:
        if groups and b.cert_hint is not None and groups[-1].cert_number == b.cert_hint:
            groups[-1].block_indices.append(b.index)
        else:
            groups.append(GroupSpec([b.index], b.cert_hint))
    return groups


def detect_page_capacity(blocks: Sequence[Block]) -> Optional[int]:
    """Rows per full PDF page, learned from the file itself.

    The largest page size is trusted only if at least two pages reach it exactly
    (a real page limit repeats; a one-off big page does not). Otherwise None.
    """
    sizes = [len(b.rows) for b in blocks]
    if not sizes:
        return None
    cap = max(sizes)
    return cap if sizes.count(cap) >= 2 and cap >= 10 else None


def suggest_groups(blocks: Sequence[Block], capacity: Optional[int] = None) -> List[GroupSpec]:
    """Suggest certificates by page fullness: a full page continues on the next page,
    a short page ends the certificate. Certificate-number hints still win.

    This is only a suggestion; the user reviews it (merge / split) before anything is written.
    """
    groups = auto_group(blocks)  # honours hints first
    cap = capacity if capacity else detect_page_capacity(blocks)
    if not cap:
        return groups
    by_index = {b.index: b for b in blocks}
    out: List[GroupSpec] = []
    prev_full = False
    for g in groups:
        first = g.block_indices[0]
        if out and prev_full and g.cert_number is None and out[-1].cert_number is None:
            out[-1].block_indices.extend(g.block_indices)
        else:
            out.append(GroupSpec(list(g.block_indices), g.cert_number))
        prev_full = len(by_index[g.block_indices[-1]].rows) >= cap
    return out


def merge_with_next(groups: Sequence[GroupSpec], i: int) -> List[GroupSpec]:
    if i < 0 or i >= len(groups) - 1:
        raise PlanError("There is no next certificate group to merge with.")
    out = _copy(groups)
    a, b = out[i], out[i + 1]
    a.block_indices.extend(b.block_indices)
    if a.rows is not None or b.rows is not None:
        if a.rows is None or b.rows is None:
            raise PlanError("Both certificates must hold their own rows before they can be merged.")
        a.rows.extend(b.rows)
    if a.cert_number is None:
        a.cert_number = b.cert_number
    del out[i + 1]
    return out


def split_group(groups: Sequence[GroupSpec], i: int, at: int) -> List[GroupSpec]:
    """Split group i after its first `at` blocks. The new second part has no cert number."""
    if i < 0 or i >= len(groups):
        raise PlanError("Invalid group.")
    if at < 1 or at >= len(groups[i].block_indices):
        raise PlanError("Split position must leave at least one page on each side.")
    if groups[i].rows is not None:
        raise PlanError("This certificate was edited: split it at a row instead.")
    out = _copy(groups)
    first = out[i]
    moved = first.block_indices[at:]
    first.block_indices = first.block_indices[:at]
    out.insert(i + 1, GroupSpec(moved, None))
    return out


def build_plan(
    blocks: Sequence[Block], groups: Sequence[GroupSpec], start_serial: int, strict: bool = True
) -> Plan:
    """Turn the user's grouping into a plan. `strict` demands that every staging block is used
    exactly once; it is switched off after the user deliberately deleted certificates."""
    if strict:
        used = [idx for g in groups for idx in g.block_indices]
        if sorted(used) != list(range(len(blocks))):
            raise PlanError("Every staging block must belong to exactly one certificate group.")
    by_index = {b.index: b for b in blocks}
    out: List[CertGroup] = []
    for n, g in enumerate(groups):
        if g.rows is not None:
            rows = list(g.rows)
        else:
            rows = []
            for idx in g.block_indices:
                rows.extend(by_index[idx].rows)
        out.append(
            CertGroup(
                serial=start_serial + n,
                cert_number=g.cert_number,
                block_indices=list(g.block_indices),
                rows=rows,
            )
        )
    return Plan(groups=out, start_serial=start_serial)
