"""Where Lazulify keeps its files, and the few settings that live outside the interface."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

APP_NAME = "Lazulify"
DEFAULT_PORT = 47800
WEB_DIR = Path(__file__).parent / "web"


def data_dir() -> Path:
    """Per-user folder for caches and settings; created on first use."""
    override = os.environ.get("LAZULIFY_HOME")
    if override:
        root = Path(override)
    elif sys.platform == "win32":
        root = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / APP_NAME
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / APP_NAME.lower()
    root.mkdir(parents=True, exist_ok=True)
    return root


class Settings:
    """A tiny JSON-backed settings file. Appearance lives in the interface, not here."""

    defaults: dict[str, Any] = {
        "audio_engine": True,
        "last_device": None,
        "window": None,
        "music_dir": None,
        "lyric_sources_off": [],
    }

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or data_dir() / "settings.json"
        self.values: dict[str, Any] = dict(self.defaults)
        try:
            loaded = json.loads(self.path.read_text("utf-8"))
            if isinstance(loaded, dict):
                self.values.update({key: loaded[key] for key in self.defaults if key in loaded})
        except (OSError, ValueError):
            pass

    def get(self, key: str) -> Any:
        return self.values.get(key, self.defaults.get(key))

    def set(self, key: str, value: Any) -> None:
        if key not in self.defaults:
            raise KeyError(key)
        if self.values.get(key) == value:
            return
        self.values[key] = value
        try:
            self.path.write_text(json.dumps(self.values, indent=2), "utf-8")
        except OSError:
            pass
