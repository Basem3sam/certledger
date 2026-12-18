"""Stage 4: cross-check new rows against what the master already contains."""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Set

from .config import REAPPEND_PROBE, SPELLING_RATIO
from .models import INFO, WARNING, Issue, Plan, MasterInfo, row_where
from .textutil import normalize_name


class HistoryIndex:
    """Lookup tables built from the master's existing (name, registry) pairs."""

    def __init__(self, pairs):
        self.by_reg: Dict[object, Dict[str, str]] = {}
        self.by_name: Dict[str, Set[object]] = {}
        for name, reg in pairs:
            n = normalize_name(name)
            self.by_reg.setdefault(reg, {}).setdefault(n, name)
            self.by_name.setdefault(n, set()).add(reg)


def detect_reappend(plan: Plan, info: MasterInfo, probe: int = REAPPEND_PROBE) -> List[Issue]:
    """Warn when the first rows of the plan already appear contiguously in the master."""
    if not plan.groups or not plan.groups[0].rows:
        return []
    needle = [(normalize_name(r.name), r.reg) for r in plan.groups[0].rows[:probe]]
    if len(needle) < 2:
        return []
    hay = [(normalize_name(n), reg) for n, reg in info.pairs]
    m = len(needle)
    for i in range(len(hay) - m + 1):
        if hay[i : i + m] == needle:
            return [
                Issue(
                    WARNING,
                    "REAPPEND_SUSPECTED",
                    "The first rows of this batch already appear in the master. Was it appended before?",
                    "batch start",
                    group=0,
                    row=0,
                )
            ]
    return []


def cross_check(plan: Plan, info: MasterInfo) -> List[Issue]:
    idx = HistoryIndex(info.pairs)
    issues: List[Issue] = []
    seen: Dict[tuple, int] = {}

    for gi, g in enumerate(plan.groups):
        for ri, r in enumerate(g.rows):
            n = normalize_name(r.name)
            where = row_where(g.serial, ri, r)

            key = (n, r.reg)
            if key in seen:
                seen[key] += 1
                if seen[key] == 2:
                    issues.append(
                        Issue(
                            INFO,
                            "DUP_IN_BATCH",
                            f"Repeated in this batch: {r.name} / {r.reg}",
                            where,
                            gi,
                            ri,
                            f"Repeated in this batch (registry {r.reg})",
                            (("Name", r.name), ("Registry", str(r.reg))),
                        )
                    )
            else:
                seen[key] = 1

            known = idx.by_reg.get(r.reg)
            if known is not None:
                if n not in known:
                    best_name, best_ratio = max(
                        ((orig, SequenceMatcher(None, n, kn).ratio()) for kn, orig in known.items()),
                        key=lambda t: t[1],
                    )
                    if best_ratio >= SPELLING_RATIO:
                        issues.append(
                            Issue(
                                WARNING,
                                "REG_NAME_SPELLING",
                                f"Registry {r.reg}: master has '{best_name}', batch has '{r.name}'.",
                                where,
                                gi,
                                ri,
                                f"Registry {r.reg}: the names look alike",
                                (("In the master", best_name), ("In this batch", r.name)),
                            )
                        )
                    else:
                        issues.append(
                            Issue(
                                WARNING,
                                "REG_NAME_DIFFERENT",
                                f"Registry {r.reg} belongs to '{best_name}' in the master, batch has '{r.name}'.",
                                where,
                                gi,
                                ri,
                                f"Registry {r.reg} belongs to a different company in the master",
                                (("In the master", best_name), ("In this batch", r.name)),
                            )
                        )
            else:
                regs = idx.by_name.get(n)
                if regs:
                    shown = ", ".join(str(x) for x in sorted(regs, key=str)[:5])
                    issues.append(
                        Issue(
                            WARNING,
                            "NAME_REG_DIFFERENT",
                            f"'{r.name}' exists in the master with registry {shown}, batch has {r.reg}.",
                            where,
                            gi,
                            ri,
                            f"Known name, other registry number (master {shown}, batch {r.reg})",
                            (("Name", r.name),),
                        )
                    )

    issues.extend(detect_reappend(plan, info))
    return issues
