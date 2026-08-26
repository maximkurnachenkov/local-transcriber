"""Точка входа приложения."""

from __future__ import annotations

import argparse
import logging
import sys
import tkinter as tk
from pathlib import Path

from src.logging_setup import configure_logging
from src.queue_controller import QueueController
from src.queue_ui import QueueSettingsWindow
from src.single_instance import acquire_queue_instance, consume_queue_settings_request, request_queue_settings
from src.transcription import prepare_windows_dlls
from src.tray import TrayController
from src.ui import TranscriberApp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Локальный транскрибатор аудио")
    parser.add_argument("file", nargs="?", type=Path, help="аудио- или видеофайл")
    parser.add_argument("--queue", action="store_true", help="запустить фоновую очередь")
    parser.add_argument("--queue-settings", action="store_true", help="после запуска открыть настройки очереди")
    return parser.parse_args()


def main() -> int:
    configure_logging()
    logging.info("Application started. Python: %s", sys.version.replace("\n", " "))
    prepare_windows_dlls()
    args = parse_args()
    if args.queue and not acquire_queue_instance():
        logging.info("Queue launch ignored because it is already running")
        if args.queue_settings:
            request_queue_settings()
        return 0
    if args.file and not args.file.is_file():
        logging.warning("File does not exist: %s", args.file)
    root = tk.Tk()
    queue = QueueController()
    settings_window: QueueSettingsWindow | None = None
    tray: TrayController | None = None

    def open_queue_settings() -> None:
        nonlocal settings_window
        if settings_window and settings_window.exists():
            settings_window.show()
        else:
            settings_window = QueueSettingsWindow(
                root,
                queue,
                on_hide=(lambda: tray.notify_minimized()) if tray else None,
            )
            settings_window.show()

    if args.queue:
        root.withdraw()
        tray = TrayController(root, queue, open_queue_settings)
        try:
            tray.run()
        except Exception:
            # Даже если область уведомлений Windows недоступна, настройки и
            # очередь должны остаться доступными, а причина — попасть в журнал.
            logging.exception("Could not initialize tray icon")
            root.deiconify()
        if queue.is_configured():
            try:
                queue.start()
            except Exception:
                logging.exception("Could not start queue at application startup")
        if args.queue_settings or not queue.is_configured():
            # На первом запуске нельзя оставлять пользователя с невидимой
            # программой: запускатель очереди сразу показывает её состояние.
            logging.info("Opening queue settings window")
            root.after(0, open_queue_settings)

        def check_settings_request() -> None:
            if consume_queue_settings_request():
                logging.info("Opening queue settings on request from launcher")
                open_queue_settings()
            root.after(300, check_settings_request)

        root.after(300, check_settings_request)
    else:
        TranscriberApp(root, args.file, open_queue_settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
