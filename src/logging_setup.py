"""Настройка журнала ошибок в папке пользователя."""

from __future__ import annotations

import logging
import os
import faulthandler
from pathlib import Path

_crash_file = None


def log_directory() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LocalTranscriber" / "logs"


def configure_logging() -> Path:
    global _crash_file
    log_dir = log_directory()
    log_file = log_dir / "transcriber.log"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(
            filename=log_file,
            encoding="utf-8",
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        # Записывает стек вызовов при падении Python внутри нативной библиотеки.
        # Файл остаётся полезным даже тогда, когда окно приложения сразу закрылось.
        _crash_file = (log_dir / "crash.log").open("a", encoding="utf-8")
        faulthandler.enable(file=_crash_file, all_threads=True)
    except OSError:
        # Журнал не должен мешать основной функции программы, например в ограниченной среде.
        logging.basicConfig(level=logging.INFO)
    logging.info("Application logging configured. Log file: %s", log_file)
    return log_file
