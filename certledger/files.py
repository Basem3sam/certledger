"""File helpers: hashing, backups, Excel lock detection."""
from __future__ import annotations

import hashlib
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import BACKUP_DIRNAME, EXPORT_DIRNAME


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def excel_lock_file(path) -> Path:
    p = Path(path)
    return p.parent / f"~${p.name}"


def is_open_in_excel(path) -> bool:
    return excel_lock_file(path).exists()


def default_export_dir(master) -> Path:
    """Where exports go unless the user picks a folder: next to the master."""
    return Path(master).parent / EXPORT_DIRNAME


def resolve_export_path(master, output=None, suffix: str = ".xlsx") -> Path:
    """Work out the full path of an export file.

    - output None            -> <master folder>/certledger_exports/<master>_export_<timestamp>.xlsx
    - output is a folder     -> same file name, inside that folder
    - output is a file path  -> used as given (extension forced to `suffix`)
    The folder is created if needed.
    """
    master = Path(master)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{master.stem}_export_{stamp}{suffix}"
    if output is None or str(output).strip() == "":
        path = default_export_dir(master) / name
    else:
        out = Path(str(output).strip())
        if out.is_dir() or out.suffix == "":
            path = out / name
        else:
            path = out.with_suffix(suffix)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def make_backup(master, backup_dir: Optional[Path] = None) -> Path:
    master = Path(master)
    folder = Path(backup_dir) if backup_dir else master.parent / BACKUP_DIRNAME
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = folder / f"{master.stem}.{stamp}{master.suffix}"
    shutil.copy2(master, dest)
    return dest
