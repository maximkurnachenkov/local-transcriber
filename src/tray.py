"""Иконка автоматической очереди в области уведомлений Windows."""

from __future__ import annotations

import os
import tkinter as tk
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

from src.autostart import set_autostart
from src.logging_setup import log_directory
from src.queue_controller import QueueController


class TrayController:
    def __init__(self, root: tk.Tk, queue: QueueController, open_settings) -> None:
        self.root = root
        self.queue = queue
        self.open_settings = open_settings
        self.icon = pystray.Icon("LocalTranscriber", "Локальный транскрибатор", self._image(), self._menu())

    @staticmethod
    def _image() -> Image.Image:
        image = Image.new("RGBA", (64, 64), (30, 80, 130, 255))
        draw = ImageDraw.Draw(image)
        draw.rectangle((15, 14, 49, 50), fill=(255, 255, 255, 255))
        draw.line((23, 25, 41, 25), fill=(30, 80, 130, 255), width=4)
        draw.line((23, 34, 41, 34), fill=(30, 80, 130, 255), width=4)
        draw.line((23, 43, 35, 43), fill=(30, 80, 130, 255), width=4)
        return image

    def _menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem("Открыть настройки", lambda *_args: self.root.after(0, self.open_settings)),
            pystray.MenuItem("Запустить очередь", lambda *_args: self.root.after(0, self._check_now)),
            pystray.MenuItem("Остановить очередь", lambda *_args: self.root.after(0, self.queue.stop)),
            pystray.MenuItem("Открыть журнал", self._open_log),
            pystray.MenuItem("Отключить автозапуск", self._disable_autostart),
            pystray.MenuItem("Выход", lambda *_args: self.root.after(0, self._exit)),
        )

    def run(self) -> None:
        self.icon.run_detached()
        self.icon.visible = True

    def notify_minimized(self) -> None:
        """Явно сообщает, что крестик окна не остановил очередь."""
        try:
            self.icon.visible = True
            self.icon.notify(
                "Очередь продолжает работать. Открыть настройки можно через значок рядом с часами.",
                "Локальный транскрибатор",
            )
        except Exception:
            # Уведомления зависят от настроек Windows и не должны мешать очереди.
            pass

    def _open_log(self, *_args) -> None:
        directory = log_directory()
        directory.mkdir(parents=True, exist_ok=True)
        os.startfile(directory)  # type: ignore[attr-defined]

    def _check_now(self) -> None:
        try:
            self.queue.check_now()
        except ValueError:
            self.open_settings()

    def _disable_autostart(self, *_args) -> None:
        set_autostart(False)
        data = self.queue.settings()
        data["queue_autostart"] = False
        self.queue.save(data)

    def _exit(self, *_args) -> None:
        # В отличие от обычной остановки, «Выход» отменяет текущую обработку
        # после безопасного фрагмента, возвращает исходник во «Входящие» и
        # закрывает всё приложение.
        self.queue.stop(cancel_current=True)
        self._wait_for_queue_stop()

    def _wait_for_queue_stop(self) -> None:
        active = self.queue.queue
        if active and active.is_running:
            self.root.after(200, self._wait_for_queue_stop)
            return
        self.icon.stop()
        self.root.destroy()
