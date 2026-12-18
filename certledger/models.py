from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Set, Tuple, Union

RegValue = Union[int, str]

ERROR = "error"
WARNING = "warning"
INFO = "info"
SEVERITY_ORDER = {ERROR: 0, WARNING: 1, INFO: 2}


@dataclass(frozen=True)
class Row:
    """One staging row: a name and a registry number."""
    name: str
    reg: Optional[RegValue]
    staging_row: int


@dataclass
class Block:
    """One staging 'page group' (header + rows)."""
    index: int
    rows: List[Row]
    header_row: Optional[int]
    cert_hint: Optional[int] = None
    manual: bool = False          # True for a certificate typed by hand (it has no PDF page)
    page: Optional[int] = None    # 1-based PDF page in the staging file (None for manual blocks)


@dataclass
class GroupSpec:
    """User decision: which blocks form one certificate, and its number.

    `rows` is None while the certificate is just a set of untouched staging blocks.
    Once the user edits it (or builds it by hand) it holds the certificate's own rows.
    """
    block_indices: List[int]
    cert_number: Optional[int] = None
    rows: Optional[List[Row]] = None


@dataclass
class CertGroup:
    """A certificate group ready to be written."""
    serial: int
    cert_number: Optional[int]
    block_indices: List[int]
    rows: List[Row]


@dataclass
class Plan:
    groups: List[CertGroup]
    start_serial: int

    @property
    def total_rows(self) -> int:
        return sum(len(g.rows) for g in self.groups)


@dataclass
class Issue:
    severity: str
    code: str
    message: str
    where: str = ""
    group: Optional[int] = None   # index of the certificate group (0-based), when known
    row: Optional[int] = None     # index of the row inside that group (0-based), when known
    short: Optional[str] = None   # message without Arabic text, for tables (the GUI shows `extra` separately)
    extra: Tuple[Tuple[str, str], ...] = ()  # labelled values, e.g. (("Master has", name), ("This batch", name))


@dataclass
class MasterInfo:
    path: Path
    sheet_name: str
    last_used_row: int
    last_data_row: int
    next_header_row: int
    last_serial: int
    last_cert: Optional[int]
    header_template_row: int
    data_template_row: int
    group_count: int
    has_vba: bool
    pairs: List[Tuple[str, RegValue]] = field(default_factory=list)
    certs: Set[int] = field(default_factory=set)
    snapshot: List[tuple] = field(default_factory=list)


def row_where(serial: int, row_index: int, row: Row) -> str:
    """Human-readable location of a row inside the plan."""
    origin = f"staging row {row.staging_row}" if row.staging_row else "added by hand"
    return f"certificate group {serial}, row {row_index + 1} ({origin})"
