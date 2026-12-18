"""Small JSON file with the user's last choices (recent files, window size, text size)."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, List, Optional, Tuple

RECENT_LIMIT = 8


def settings_dir() -> Path:
    override = os.environ.get("CERTLEDGER_HOME")
    return Path(override) if override else Path.home() / ".certledger"


class Settings:
    def __init__(self, path=None) -> None:
        self.path = Path(path) if path else settings_dir() / "settings.json"
        self.data: dict = {}
        self.load()

    def load(self) -> None:
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, ValueError):
            self.data = {}

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass  # settings are a convenience; never break the app because of them

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.data[key] = value

    # dict-style access (the GUI uses both styles)
    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.data[key] = value

    def __contains__(self, key: object) -> bool:
        return key in self.data

    def recent(self, key: str) -> List[str]:
        items = self.data.get(key, [])
        return [str(x) for x in items] if isinstance(items, list) else []

    def add_recent(self, key: str, value: str) -> None:
        value = str(value)
        items = [x for x in self.recent(key) if x != value]
        items.insert(0, value)
        self.data[key] = items[:RECENT_LIMIT]


# ---------------------------------------------------------------------------- helpers
def load_settings(path=None) -> Settings:
    """Load the user's settings (an empty one if the file is missing or damaged)."""
    return Settings(path)


def save_settings(settings: Settings) -> None:
    settings.save()


# ---------------------------------------------------------------------------- drafts
def drafts_dir() -> Path:
    return settings_dir() / "drafts"


def _draft_path(key: str) -> Path:
    safe = "".join(c for c in str(key) if c.isalnum() or c in "-_") or "draft"
    return drafts_dir() / f"{safe}.json"


def save_draft(key: str, data: dict) -> bool:
    """Auto-save a draft. Returns True on success; never raises."""
    try:
        path = _draft_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except (OSError, TypeError, ValueError):
        return False


def load_draft(key: str) -> Optional[Tuple[dict, float]]:
    """Return (draft data, last-modified timestamp), or None if there is no usable draft."""
    path = _draft_path(key)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        mtime = path.stat().st_mtime
    except (OSError, ValueError):
        return None
    return (data, mtime) if isinstance(data, dict) else None


def delete_draft(key: str) -> None:
    try:
        _draft_path(key).unlink()
    except OSError:
        pass
