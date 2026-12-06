"""Точка входа приложения."""

from __future__ import annotations

import argparse
import logging
import os
import queue as thread_queue
import sys
import tkinter as tk
from pathlib import Path

from src.logging_setup import configure_logging
from src.queue_controller import QueueController
from src.queue_ui import QueueSettingsWindow
from src.autostart import set_autostart
from src.logging_setup import log_directory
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
    sessions_enabled = (
        not getattr(sys, "frozen", False)
        or Path(sys.executable).with_name("sessions.enabled").is_file()
    )
    queue = QueueController(sessions_enabled=sessions_enabled)
    settings_window: QueueSettingsWindow | None = None
    tray: TrayController | None = None
    tray_commands: thread_queue.SimpleQueue[str] = thread_queue.SimpleQueue()

    def open_queue_settings() -> None:
        nonlocal settings_window
        if settings_window and settings_window.exists():
            settings_window.show()
        else:
            settings_window = QueueSettingsWindow(
                root,
                queue,
                can_hide_to_tray=tray is not None,
            )
            settings_window.show()

    if args.queue:
        root.withdraw()
        tray = TrayController(tray_commands)
        try:
            tray.run()
        except Exception:
            # Даже если область уведомлений Windows недоступна, настройки и
            # очередь должны остаться доступными, а причина — попасть в журнал.
            logging.exception("Could not initialize tray icon")
            tray = None
        if queue.is_configured():
            try:
                queue.start()
            except Exception:
                logging.exception("Could not start queue at application startup")
        if args.queue_settings or not queue.is_configured() or tray is None:
            # На первом запуске нельзя оставлять пользователя с невидимой
            # программой: запускатель очереди сразу показывает её состояние.
            logging.info("Opening queue settings window")
            root.after(0, open_queue_settings)

        def check_settings_request() -> None:
            if consume_queue_settings_request():
                logging.info("Opening queue settings on request from launcher")
                open_queue_settings()
            root.after(1000, check_settings_request)

        def wait_for_queue_stop() -> None:
            active = queue.queue
            if active and active.is_running:
                root.after(200, wait_for_queue_stop)
                return
            if tray:
                tray.stop()
            root.destroy()

        def consume_tray_commands() -> None:
            while True:
                try:
                    command = tray_commands.get_nowait()
                except thread_queue.Empty:
                    break
                if command == "open_settings":
                    open_queue_settings()
                elif command == "check_now":
                    try:
                        queue.check_now()
                    except ValueError:
                        open_queue_settings()
                elif command == "stop":
                    queue.stop()
                elif command == "open_log":
                    directory = log_directory()
                    directory.mkdir(parents=True, exist_ok=True)
                    os.startfile(directory)  # type: ignore[attr-defined]
                elif command == "disable_autostart":
                    set_autostart(False)
                    data = queue.settings()
                    data["queue_autostart"] = False
                    queue.save(data)
                elif command == "exit":
                    # Отмена проверяется между безопасными фрагментами; очередь
                    # вернёт исходник из «_В работе» в его входной каталог.
                    queue.stop(cancel_current=True)
                    wait_for_queue_stop()
                    return
            root.after(250, consume_tray_commands)

        root.after(1000, check_settings_request)
        root.after(250, consume_tray_commands)
    else:
        TranscriberApp(root, args.file, open_queue_settings)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
