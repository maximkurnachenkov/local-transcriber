"""Чтение и сохранение простых пользовательских настроек."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_SETTINGS = {"test_first_six_minutes": True}


def settings_path() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / "LocalTranscriber"
    return base / "settings.json"


def load_settings() -> dict[str, str | bool]:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return DEFAULT_SETTINGS.copy()
        return {**DEFAULT_SETTINGS, **{key: value for key, value in data.items() if key in DEFAULT_SETTINGS}}
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SETTINGS.copy()


def save_settings(settings: dict[str, str | bool]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
