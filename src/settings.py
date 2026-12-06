"""Чтение и сохранение простых пользовательских настроек."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_SETTINGS = {
    "test_first_six_minutes": False,
    "queue_input_dir": "",
    "queue_sessions_dir": "",
    "queue_output_dir": "",
    "queue_processed_dir": "",
    "queue_errors_dir": "",
    "queue_base_dir": "",
    "queue_interval_minutes": 1,
    "queue_test_mode": False,
    "queue_autostart": False,
}


def settings_path() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / "LocalTranscriber"
    return base / "settings.json"


def load_settings() -> dict[str, str | bool | int]:
    path = settings_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return DEFAULT_SETTINGS.copy()
        settings = {**DEFAULT_SETTINGS, **{key: value for key, value in data.items() if key in DEFAULT_SETTINGS}}
        # Старые настройки были сохранены до появления каталога «Сессии».
        # Восстанавливаем новый путь рядом с остальными папками очереди.
        if not str(settings["queue_sessions_dir"]).strip():
            base = str(settings["queue_base_dir"]).strip()
            incoming = str(settings["queue_input_dir"]).strip()
            if base:
                settings["queue_sessions_dir"] = str(Path(base) / "Сессии")
            elif incoming:
                settings["queue_sessions_dir"] = str(Path(incoming).parent / "Сессии")
        return settings
    except (OSError, json.JSONDecodeError):
        return DEFAULT_SETTINGS.copy()


def save_settings(settings: dict[str, str | bool | int]) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    # Разные окна меняют разные настройки. Сохраняем их вместе, а не затираем
    # параметры очереди при обычной ручной расшифровке.
    merged = {**load_settings(), **{key: value for key, value in settings.items() if key in DEFAULT_SETTINGS}}
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
