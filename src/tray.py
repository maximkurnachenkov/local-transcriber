"""Иконка автоматической очереди в области уведомлений Windows."""

from __future__ import annotations

import queue
import threading

import pystray
from PIL import Image, ImageDraw

class TrayController:
    """Значок возле часов.

    Pystray вызывает пункты меню в своём потоке. Tkinter из него вызывать
    нельзя: это бывает причиной зависаний и мерцания окон. Поэтому значок
    передаёт короткие команды главному потоку через безопасную очередь.
    """

    def __init__(self, commands: queue.SimpleQueue[str]) -> None:
        self.commands = commands
        self._ready = threading.Event()
        self._startup_error: Exception | None = None
        # У pystray порядок аргументов: name, icon, title, menu. Именованные
        # параметры защищают от подмены картинки строкой заголовка.
        self.icon = pystray.Icon(
            "LocalTranscriber",
            icon=self._image(),
            title="Локальный транскрибатор",
            menu=self._menu(),
        )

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
            pystray.MenuItem("Открыть настройки", lambda *_args: self._command("open_settings")),
            pystray.MenuItem("Проверить сейчас / запустить очередь", lambda *_args: self._command("check_now")),
            pystray.MenuItem("Остановить очередь после текущего файла", lambda *_args: self._command("stop")),
            pystray.MenuItem("Открыть журнал", lambda *_args: self._command("open_log")),
            pystray.MenuItem("Отключить автозапуск", lambda *_args: self._command("disable_autostart")),
            pystray.MenuItem("Выход", lambda *_args: self._command("exit")),
        )

    def run(self) -> None:
        def show_icon(icon: pystray.Icon) -> None:
            try:
                icon.visible = True
            except Exception as error:
                self._startup_error = error
            finally:
                self._ready.set()

        self.icon.run_detached(show_icon)
        if not self._ready.wait(timeout=3):
            self.icon.stop()
            raise RuntimeError("Значок возле часов не подтвердил запуск за 3 секунды.")
        if self._startup_error:
            self.icon.stop()
            raise RuntimeError("Не удалось показать значок возле часов.") from self._startup_error

    def notify_minimized(self) -> None:
        """Явно сообщает, что крестик окна не остановил очередь."""
        try:
            self.icon.notify(
                "Очередь продолжает работать. Открыть настройки можно через значок рядом с часами.",
                "Локальный транскрибатор",
            )
        except Exception:
            # Уведомления зависят от настроек Windows и не должны мешать очереди.
            pass

    def _command(self, name: str) -> None:
        self.commands.put(name)

    def stop(self) -> None:
        self.icon.stop()
