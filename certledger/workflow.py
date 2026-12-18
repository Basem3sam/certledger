"""Controller that holds the working state. No UI code here (easy to test)."""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import grouping
from .writer import AppendResult, append_plan, undo_last
from .consistency import cross_check
from .errors import AppendError, PlanError
from .files import resolve_export_path, sha256_file
from .history import log_path_for, staging_already_appended
from .models import ERROR, SEVERITY_ORDER, WARNING, Block, GroupSpec, Issue, Plan, Row, MasterInfo
from .textutil import normalize_name, parse_int_like, parse_reg, to_western_digits
from .staging_reader import read_staging
from .master_inspector import inspect_master
from .validation import validate_blocks, validate_plan, validate_plan_rows

MAX_UNDO = 200
DRAFT_VERSION = 1


def _copy_blocks(blocks: Sequence[Block]) -> List[Block]:
    return [replace(b, rows=list(b.rows)) for b in blocks]


def _copy_groups(groups: Sequence[GroupSpec]) -> List[GroupSpec]:
    return [GroupSpec(list(g.block_indices), g.cert_number, None if g.rows is None else list(g.rows))
            for g in groups]


def _shift_positions(count: int, indices: Sequence[int], delta: int) -> Tuple[List[int], List[int]]:
    """Move the chosen positions of a list of `count` items by `delta` places (clamped at the ends).

    Returns (new order as a list of old positions, new positions of the chosen items).
    An unchanged order is returned when nothing can move.
    """
    chosen = sorted({k for k in indices if 0 <= k < count})
    order = list(range(count))
    if not chosen or delta == 0:
        return order, chosen
    delta = max(delta, -chosen[0]) if delta < 0 else min(delta, count - 1 - chosen[-1])
    if delta == 0:
        return order, chosen
    targets = {k + delta: k for k in chosen}
    rest = iter(k for k in order if k not in set(chosen))
    new_order = [targets[pos] if pos in targets else next(rest) for pos in range(count)]
    return new_order, sorted(targets)


class Workflow:
    def __init__(self) -> None:
        self.staging_path: Optional[Path] = None
        self.master_path: Optional[Path] = None
        self.staging_sha: Optional[str] = None
        self.blocks: List[Block] = []
        self.groups: List[GroupSpec] = []
        self.info: Optional[MasterInfo] = None
        self.issues: List[Issue] = []
        self.allow_dropped = False            # True after the user deleted staging pages on purpose
        self._orig_blocks: List[Block] = []   # the staging pages exactly as read (for "reset / suggest")
        self._row_page: Dict[int, int] = {}   # staging row -> PDF page (to show pages of edited certificates)
        self._undo_stack: List[tuple] = []
        self._redo_stack: List[tuple] = []

    # ---- loading -------------------------------------------------------
    def load_master(self, path, sheet: Optional[str] = None) -> MasterInfo:
        self.info = inspect_master(path, sheet)
        self.master_path = Path(path)
        self.issues = []
        return self.info

    def load_staging(self, path, sheet: Optional[str] = None) -> List[Block]:
        blocks = read_staging(path, sheet)
        for b in blocks:
            b.page = b.index + 1
        self.blocks = blocks
        self._orig_blocks = _copy_blocks(blocks)
        self.groups = grouping.auto_group(self.blocks)
        self.staging_path = Path(path)
        self.staging_sha = sha256_file(path)
        self.issues = []
        self.allow_dropped = False
        self._index_rows()
        self._undo_stack.clear()
        self._redo_stack.clear()
        return self.blocks

    def start_manual_batch(self) -> None:
        """Begin a batch with no staging file: the certificates are typed by hand."""
        if self.info is None:
            raise PlanError("Load the master file first.")
        self.staging_path = None
        self.staging_sha = None
        self.blocks = []
        self.groups = []
        self._orig_blocks = []
        self._row_page = {}
        self.issues = []
        self.allow_dropped = False
        self._undo_stack.clear()
        self._redo_stack.clear()

    def _index_rows(self) -> None:
        self._row_page = {
            r.staging_row: b.page
            for b in self.blocks if not b.manual and b.page is not None
            for r in b.rows if r.staging_row
        }

    @property
    def ready(self) -> bool:
        """True when the master is loaded and there is at least one certificate to check."""
        return self.info is not None and bool(self.groups)

    @property
    def total_rows(self) -> int:
        return sum(len(self.group_rows(i)) for i in range(len(self.groups)))

    # ---- undo / redo of editing steps ------------------------------------
    def _snapshot(self) -> tuple:
        return (_copy_groups(self.groups), _copy_blocks(self.blocks), self.allow_dropped)

    def _restore(self, snap: tuple) -> None:
        groups, blocks, dropped = snap
        self.groups = _copy_groups(groups)
        self.blocks = _copy_blocks(blocks)
        self.allow_dropped = dropped
        self.issues = []
        self._index_rows()

    def checkpoint(self) -> None:
        """Remember the current state so the next change can be undone."""
        self._undo_stack.append(self._snapshot())
        del self._undo_stack[:-MAX_UNDO]
        self._redo_stack.clear()
        self.issues = []

    def mark_clean(self) -> None:
        """Forget the editing history (used right after loading or saving)."""
        self._undo_stack.clear()
        self._redo_stack.clear()

    @property
    def can_undo_edit(self) -> bool:
        return bool(self._undo_stack)

    @property
    def can_redo_edit(self) -> bool:
        return bool(self._redo_stack)

    @property
    def dirty(self) -> bool:
        """True when the user changed something that has not been written yet."""
        return bool(self._undo_stack)

    @property
    def has_edits(self) -> bool:
        """True when some certificate holds hand-edited rows or certificates were deleted."""
        return self.allow_dropped or any(g.rows is not None for g in self.groups)

    def undo_edit(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append(self._snapshot())
        self._restore(self._undo_stack.pop())
        return True

    def redo_edit(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append(self._snapshot())
        self._restore(self._redo_stack.pop())
        return True

    def _commit(self, new_groups: List[GroupSpec], new_blocks: Optional[List[Block]] = None) -> None:
        self.checkpoint()
        if new_blocks is not None:
            self.blocks = new_blocks
            self._index_rows()
        self.groups = new_groups

    # ---- helpers ---------------------------------------------------------
    def _block_rows(self, block_indices: Sequence[int]) -> List[Row]:
        by_index = {b.index: b for b in self.blocks}
        rows: List[Row] = []
        for idx in block_indices:
            rows.extend(by_index[idx].rows)
        return rows

    def _own_rows(self, i: int) -> List[Row]:
        """The editable row list of certificate i (created from its pages the first time)."""
        g = self.groups[i]
        if g.rows is None:
            g.rows = self._block_rows(g.block_indices)
        return g.rows

    def _check_group(self, i: int) -> None:
        if not isinstance(i, int) or not 0 <= i < len(self.groups):
            raise PlanError("Invalid certificate group.")

    def _check_row(self, i: int, r: int) -> None:
        self._check_group(i)
        if not isinstance(r, int) or not 0 <= r < len(self._own_rows(i)):
            raise PlanError("Invalid row.")

    @staticmethod
    def _parse_cert(text: Optional[str]) -> Optional[int]:
        text = (text or "").strip()
        if text == "":
            return None
        value = parse_int_like(text)
        if value is None:
            raise ValueError("Certificate number must contain digits only.")
        return value

    # ---- grouping ------------------------------------------------------
    def suggest_grouping(self, capacity: Optional[int] = None) -> int:
        """Replace the grouping with a page-fullness suggestion. Returns the group count."""
        if not self._orig_blocks:
            raise PlanError("Load the staging file first.")
        blocks = _copy_blocks(self._orig_blocks)
        self._commit(grouping.suggest_groups(blocks, capacity), blocks)
        self.allow_dropped = False
        return len(self.groups)

    def reset_grouping(self) -> int:
        """Throw away all edits and go back to one certificate per PDF page (hints merged)."""
        if not self._orig_blocks:
            raise PlanError("Load the staging file first.")
        blocks = _copy_blocks(self._orig_blocks)
        self._commit(grouping.auto_group(blocks), blocks)
        self.allow_dropped = False
        return len(self.groups)

    def set_certs_bulk(self, text: str) -> int:
        """Assign pasted certificate numbers (any mix of spaces, commas, new lines) to the groups, in order."""
        items = [t for t in re.split(r"[\s,;\u060c]+", text or "") if t]
        if len(items) != len(self.groups):
            raise ValueError(
                f"You gave {len(items)} number(s) but there are {len(self.groups)} certificate group(s)."
            )
        values = []
        for t in items:
            v = parse_int_like(t)
            if v is None:
                raise ValueError(f"Not a certificate number: {t}")
            values.append(v)
        self.checkpoint()
        for g, v in zip(self.groups, values):
            g.cert_number = v
        return len(values)

    def merge_with_next(self, i: int) -> None:
        if any(g.rows is not None for g in self.groups[max(i, 0): i + 2]):
            for k in (i, i + 1):
                if 0 <= k < len(self.groups):
                    self._own_rows(k)
        self._commit(grouping.merge_with_next(self.groups, i))

    def split_group(self, i: int, at: int) -> None:
        """Split after the first `at` PDF pages (only for certificates not edited by hand)."""
        self._commit(grouping.split_group(self.groups, i, at))

    def split_at_row(self, i: int, r: int) -> int:
        """Rows from index r onward become a new certificate right after this one (no number yet).
        Returns the position of the new certificate."""
        self._check_group(i)
        rows = self._own_rows(i)
        if not 0 < r < len(rows):
            raise PlanError("Choose a row that is not the first one, so both certificates keep at least one row.")
        self.checkpoint()
        g = self.groups[i]
        moved = g.rows[r:]
        g.rows = g.rows[:r]
        self.groups.insert(i + 1, GroupSpec([], None, moved))
        return i + 1

    def set_cert(self, i: int, text: Optional[str]) -> None:
        value = self._parse_cert(text)
        self._check_group(i)
        if self.groups[i].cert_number == value:
            return
        self.checkpoint()
        self.groups[i].cert_number = value

    def add_group(self, at: Optional[int] = None, cert_text: str = "") -> int:
        """Insert an empty certificate (typed by hand) at position `at` (default: the end)."""
        cert = self._parse_cert(cert_text)
        at = len(self.groups) if at is None else max(0, min(at, len(self.groups)))
        self.checkpoint()
        idx = len(self.blocks)
        self.blocks.append(Block(index=idx, rows=[], header_row=None, manual=True))
        self.groups.insert(at, GroupSpec([idx], cert, []))
        return at

    def delete_group(self, i: int) -> None:
        self._check_group(i)
        self.checkpoint()
        gone = set(self.groups[i].block_indices)
        if any(not b.manual for b in self.blocks if b.index in gone):
            self.allow_dropped = True
        del self.groups[i]
        if gone:
            keep = [b for b in self.blocks if b.index not in gone]
            remap = {b.index: n for n, b in enumerate(keep)}
            for b in keep:
                b.index = remap[b.index]
            for g in self.groups:
                g.block_indices = [remap[k] for k in g.block_indices if k in remap]
            self.blocks = keep
            self._index_rows()

    def move_group(self, i: int, target: int) -> int:
        """Move certificate i to position `target`. Serial numbers follow the new order."""
        self._check_group(i)
        if not isinstance(target, int) or not 0 <= target < len(self.groups):
            raise PlanError("Invalid certificate group.")
        if i == target:
            return i
        self.checkpoint()
        self.groups.insert(target, self.groups.pop(i))
        return target

    def shift_groups(self, indices: Sequence[int], delta: int) -> List[int]:
        """Move the chosen certificates up (-1) or down (+1); a large delta goes to the very top/bottom."""
        for k in indices:
            self._check_group(k)
        order, new = _shift_positions(len(self.groups), indices, delta)
        if order == list(range(len(self.groups))):
            return new
        self.checkpoint()
        self.groups = [self.groups[k] for k in order]
        return new

    def sort_groups_by_cert(self) -> bool:
        """Order the certificates by number (empty numbers last). False if already in that order."""
        def key(g: GroupSpec):
            return (g.cert_number is None, g.cert_number or 0)
        new = sorted(self.groups, key=key)          # stable
        if all(a is b for a, b in zip(new, self.groups)):
            return False
        self.checkpoint()
        self.groups = new
        return True

    def group_rows(self, i: int) -> List[Row]:
        g = self.groups[i]
        if g.rows is not None:
            return list(g.rows)
        return self._block_rows(g.block_indices)

    def group_pages(self, i: int) -> List[int]:
        """PDF page numbers (1-based) that the rows of certificate i came from (none for hand-typed ones)."""
        g = self.groups[i]
        if g.rows is None:
            by_index = {b.index: b for b in self.blocks}
            return [by_index[k].page for k in g.block_indices
                    if k in by_index and not by_index[k].manual and by_index[k].page is not None]
        return sorted({self._row_page[r.staging_row] for r in g.rows if r.staging_row in self._row_page})

    # ---- row editing -----------------------------------------------------
    def update_row(self, i: int, r: int, name: Optional[str] = None, reg_text: Optional[str] = None) -> bool:
        """Change a row's name and/or registry number (None = leave as is). Returns True if changed."""
        self._check_row(i, r)
        row = self._own_rows(i)[r]
        new_name = row.name if name is None else name.strip()
        new_reg = row.reg if reg_text is None else parse_reg(to_western_digits(reg_text.strip()))
        if new_name == row.name and new_reg == row.reg:
            return False
        self.checkpoint()
        self.groups[i].rows[r] = replace(row, name=new_name, reg=new_reg)
        return True

    def add_row(self, i: int, name: str = "", reg_text: str = "", at: Optional[int] = None) -> int:
        """Add a row typed by hand. Returns its position."""
        self._check_group(i)
        rows = self._own_rows(i)
        at = len(rows) if at is None else max(0, min(at, len(rows)))
        new_row = Row((name or "").strip(), parse_reg(to_western_digits((reg_text or "").strip())), 0)
        self.checkpoint()
        self.groups[i].rows.insert(at, new_row)
        return at

    def delete_rows(self, i: int, indices: Sequence[int]) -> int:
        """Delete rows. Returns how many were deleted."""
        self._check_group(i)
        rows = self._own_rows(i)
        drop = set(indices)
        if any(not isinstance(k, int) or not 0 <= k < len(rows) for k in drop):
            raise PlanError("Invalid row.")
        if not drop:
            return 0
        self.checkpoint()
        self.groups[i].rows = [r for k, r in enumerate(self.groups[i].rows) if k not in drop]
        return len(drop)

    def shift_rows(self, i: int, indices: Sequence[int], delta: int) -> List[int]:
        """Move the chosen rows up (-1) or down (+1); a large delta goes to the very top/bottom.
        Returns their new positions."""
        self._check_group(i)
        rows = self._own_rows(i)
        for k in indices:
            if not isinstance(k, int) or not 0 <= k < len(rows):
                raise PlanError("Invalid row.")
        order, new = _shift_positions(len(rows), indices, delta)
        if order == list(range(len(rows))):
            return new
        self.checkpoint()
        self.groups[i].rows = [rows[k] for k in order]
        return new

    def move_row(self, i: int, frm: int, to: int) -> int:
        """Move one row to position `to` inside its certificate. Returns the new position."""
        self._check_row(i, frm)
        rows = self._own_rows(i)
        if not isinstance(to, int) or not 0 <= to < len(rows):
            raise PlanError("Invalid row.")
        if frm == to:
            return to
        self.checkpoint()
        rows = self.groups[i].rows
        rows.insert(to, rows.pop(frm))
        return to

    def move_rows(self, i: int, indices: Sequence[int], target: int) -> int:
        """Move rows to the end of another certificate. Returns how many rows were moved."""
        self._check_group(i)
        self._check_group(target)
        rows = self._own_rows(i)
        chosen = sorted(set(indices))
        if any(not isinstance(k, int) or not 0 <= k < len(rows) for k in chosen):
            raise PlanError("Invalid row.")
        if i == target or not chosen:
            return 0
        self._own_rows(target)
        self.checkpoint()
        src, dst = self.groups[i], self.groups[target]
        dst.rows.extend(src.rows[k] for k in chosen)
        src.rows = [r for k, r in enumerate(src.rows) if k not in set(chosen)]
        return len(chosen)

    def sort_rows(self, i: int) -> bool:
        """Sort a certificate's rows by name (Arabic letter variants ignored). False if already sorted."""
        self._check_group(i)
        rows = self._own_rows(i)
        new = sorted(rows, key=lambda r: (normalize_name(r.name), r.name))      # stable
        if all(a is b for a, b in zip(new, rows)):
            return False
        self.checkpoint()
        self.groups[i].rows = new
        return True

    def replace_text(self, old: str, new: str) -> int:
        """Find & replace inside every name. Returns the number of rows changed."""
        if not old:
            raise ValueError("Type the text to find.")
        changes: Dict[int, Dict[int, str]] = {}
        for gi in range(len(self.groups)):
            for ri, row in enumerate(self.group_rows(gi)):
                if old in row.name:
                    changes.setdefault(gi, {})[ri] = row.name.replace(old, new).strip()
        count = sum(len(v) for v in changes.values())
        if not count:
            return 0
        self.checkpoint()
        for gi, per_row in changes.items():
            rows = self._own_rows(gi)
            for ri, name in per_row.items():
                rows[ri] = replace(rows[ri], name=name)
        return count

    # ---- searching -------------------------------------------------------
    def find(self, text: str) -> List[Tuple[int, int]]:
        """(group, row) of every row whose name / registry number matches, plus (group, 0) for a
        matching certificate number. Arabic letter variants and digit styles are ignored."""
        q = to_western_digits((text or "").strip())
        if not q:
            return []
        qn = normalize_name(q)
        hits: List[Tuple[int, int]] = []
        for gi, g in enumerate(self.groups):
            cert_hit = g.cert_number is not None and q in str(g.cert_number)
            if cert_hit:
                hits.append((gi, 0))
            for ri, r in enumerate(self.group_rows(gi)):
                if qn in normalize_name(r.name) or q in str(r.reg if r.reg is not None else ""):
                    if not (cert_hit and ri == 0 and hits and hits[-1] == (gi, 0)):
                        hits.append((gi, ri))
        return hits

    def matching_groups(self, text: str) -> Dict[int, Set[int]]:
        """{certificate: {row positions}} for everything that matches `text` (see `find`)."""
        out: Dict[int, Set[int]] = {}
        for gi, ri in self.find(text):
            out.setdefault(gi, set()).add(ri)
        return out

    # ---- drafts ------------------------------------------------------------
    @staticmethod
    def _row_to_json(r: Row) -> list:
        return [r.name, r.reg, r.staging_row]

    def draft_dict(self) -> dict:
        """Everything needed to continue this work later (JSON-friendly)."""
        return {
            "app": "certledger-draft",
            "version": DRAFT_VERSION,
            "staging_sha": self.staging_sha,
            "staging_path": str(self.staging_path) if self.staging_path else None,
            "allow_dropped": self.allow_dropped,
            "blocks": [
                {"index": b.index, "header_row": b.header_row, "cert_hint": b.cert_hint,
                 "manual": b.manual, "page": b.page, "rows": [self._row_to_json(r) for r in b.rows]}
                for b in self.blocks
            ],
            "groups": [
                {"blocks": list(g.block_indices), "cert": g.cert_number,
                 "rows": None if g.rows is None else [self._row_to_json(r) for r in g.rows]}
                for g in self.groups
            ],
        }

    @staticmethod
    def _row_from_json(item) -> Row:
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise ValueError("bad row")
        name, reg, srow = item
        if not isinstance(name, str) or isinstance(srow, bool) or not isinstance(srow, int) or srow < 0:
            raise ValueError("bad row")
        if isinstance(reg, bool) or not (reg is None or isinstance(reg, (int, str))):
            raise ValueError("bad row")
        return Row(name, reg, srow)

    def apply_draft(self, data: dict) -> None:
        """Load a saved draft. Raises ValueError (and changes nothing) if it cannot be used."""
        try:
            if not isinstance(data, dict) or not isinstance(data.get("blocks"), list) \
                    or not isinstance(data.get("groups"), list):
                raise ValueError("this is not a CertLedger draft")
            sha = data.get("staging_sha")
            if self.staging_sha and sha and sha != self.staging_sha:
                raise ValueError("this draft belongs to a different staging file")

            blocks: List[Block] = []
            remap: Dict[int, int] = {}
            for pos, b in enumerate(data["blocks"]):
                old = b.get("index", pos)
                if isinstance(old, bool) or not isinstance(old, int) or old in remap:
                    raise ValueError("bad block numbers")
                remap[old] = pos
                hint = b.get("cert_hint")
                header = b.get("header_row")
                page = b.get("page")
                for v in (hint, header, page):
                    if v is not None and (isinstance(v, bool) or not isinstance(v, int)):
                        raise ValueError("bad block data")
                blocks.append(Block(pos, [self._row_from_json(x) for x in b["rows"]], header, hint,
                                    bool(b.get("manual", False)), page))

            groups: List[GroupSpec] = []
            used: Set[int] = set()
            for g in data["groups"]:
                refs = g["blocks"]
                if not isinstance(refs, list) or any(k not in remap for k in refs):
                    raise ValueError("a certificate refers to a page that is not in the draft")
                new_refs = [remap[k] for k in refs]
                if used & set(new_refs):
                    raise ValueError("a page is used by two certificates")
                used |= set(new_refs)
                cert = g.get("cert")
                if cert is not None and (isinstance(cert, bool) or not isinstance(cert, int)):
                    raise ValueError("bad certificate number")
                rows = g.get("rows")
                groups.append(GroupSpec(new_refs, cert,
                                        None if rows is None else [self._row_from_json(x) for x in rows]))
            dropped = bool(data.get("allow_dropped", False))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f"The draft is damaged ({exc.__class__.__name__}).") from exc
        except ValueError as exc:
            raise ValueError(f"The draft cannot be used: {exc}.") from exc

        self.checkpoint()                 # so the whole load can be undone
        self.blocks = blocks
        self.groups = groups
        self.allow_dropped = dropped
        self._index_rows()

    # ---- planning / checks ----------------------------------------------
    def build_plan(self) -> Plan:
        if self.info is None or not self.groups:
            raise PlanError("Load the master file and add at least one certificate first.")
        return grouping.build_plan(
            self.blocks, self.groups, self.info.last_serial + 1, strict=not self.allow_dropped
        )

    def run_checks(self) -> List[Issue]:
        if self.info is None or not self.groups:
            raise PlanError("Load the master file and add at least one certificate first.")
        issues: List[Issue] = []
        try:
            plan = self.build_plan()
        except PlanError as exc:
            issues.extend(validate_blocks(self.blocks))
            issues.append(Issue(ERROR, "PLAN_INVALID", str(exc)))
        else:
            issues.extend(validate_plan_rows(plan))
            issues.extend(validate_plan(plan, self.info))
            issues.extend(cross_check(plan, self.info))

        if self.staging_sha and staging_already_appended(
            log_path_for(self.info.path), self.staging_sha, self.info.path
        ):
            issues.append(
                Issue(
                    WARNING,
                    "SOURCE_ALREADY_APPENDED",
                    "This exact staging file was already appended to this master.",
                    "history log",
                )
            )

        issues.sort(key=lambda i: (SEVERITY_ORDER.get(i.severity, 9), -1 if i.group is None else i.group, -1 if i.row is None else i.row))
        self.issues = issues
        return issues

    def has_errors(self) -> bool:
        return any(i.severity == ERROR for i in self.issues)

    # ---- writing -------------------------------------------------------
    def append(self, output_path=None) -> AppendResult:
        self.run_checks()
        if self.has_errors():
            raise AppendError("Fix the errors before appending.")
        plan = self.build_plan()
        result = append_plan(
            plan,
            self.info,
            staging_path=self.staging_path,
            staging_sha=self.staging_sha,
            output_path=output_path,
        )
        if result.in_place:
            self.load_master(self.master_path, self.info.sheet_name)
        self.blocks = []
        self.groups = []
        self._orig_blocks = []
        self._row_page = {}
        self.issues = []
        self.allow_dropped = False
        self._undo_stack.clear()
        self._redo_stack.clear()
        return result

    def export_xlsx(self, output=None) -> AppendResult:
        """Append into a NEW macro-free .xlsx file; the master is left untouched.

        `output` may be None (default folder next to the master), a folder, or a file path.
        """
        path = resolve_export_path(self.info.path, output, ".xlsx") if self.info else None
        if path is None:
            raise AppendError("Load the master file first.")
        return self.append(output_path=path)

    def undo(self, force: bool = False) -> dict:
        if self.master_path is None:
            raise AppendError("Choose the master file first.")
        entry = undo_last(self.master_path, force=force)
        sheet = self.info.sheet_name if self.info else None
        self.load_master(self.master_path, sheet)
        return entry
