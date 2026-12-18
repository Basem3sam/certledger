"""Append-only JSON-lines history log, stored next to the master file."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .config import HISTORY_FILENAME


def log_path_for(master) -> Path:
    return Path(master).parent / HISTORY_FILENAME


def new_entry_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def read_entries(log_path) -> List[dict]:
    p = Path(log_path)
    if not p.exists():
        return []
    out: List[dict] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def append_entry(log_path, entry: dict) -> None:
    p = Path(log_path)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _undone_ids(entries: List[dict]) -> set:
    return {e.get("undoes") for e in entries if e.get("type") == "undo"}


def active_appends(entries: List[dict], master) -> List[dict]:
    """In-place appends to `master` that have not been undone."""
    t = str(Path(master).resolve())
    undone = _undone_ids(entries)
    return [
        e
        for e in entries
        if e.get("type") == "append"
        and e.get("in_place")
        and e.get("master") == t
        and e.get("id") not in undone
    ]


def last_active_append(log_path, master) -> Optional[dict]:
    items = active_appends(read_entries(log_path), master)
    return items[-1] if items else None


def staging_already_appended(log_path, staging_sha: str, master) -> bool:
    return any(
        e.get("staging_sha256") == staging_sha
        for e in active_appends(read_entries(log_path), master)
    )
