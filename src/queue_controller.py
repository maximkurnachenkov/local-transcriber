"""Связка сохранённых настроек и фоновой очереди."""

from __future__ import annotations

from dataclasses import replace
import logging
from pathlib import Path
from typing import Callable

from src.autostart import set_autostart
from src.queue_service import QueueConfig, QueueStatus, TranscriptionQueue
from src.settings import load_settings, save_settings


class QueueController:
    def __init__(self, status_callback: Callable[[QueueStatus], None] | None = None) -> None:
        self._status_callback = status_callback or (lambda _status: None)
        self.queue: TranscriptionQueue | None = None
        self.status = QueueStatus()

    def settings(self) -> dict[str, str | bool | int]:
        return load_settings()

    def is_configured(self, settings: dict[str, str | bool | int] | None = None) -> bool:
        data = settings or self.settings()
        return all(str(data[key]).strip() for key in (
            "queue_input_dir", "queue_sessions_dir", "queue_output_dir", "queue_processed_dir", "queue_errors_dir"
        ))

    def save(self, values: dict[str, str | bool | int]) -> None:
        try:
            set_autostart(bool(values.get("queue_autostart", False)))
        except OSError as error:
            # Автозапуск — дополнительная функция. Запрет на изменение реестра
            # не должен мешать обычной очереди.
            logging.warning("Could not configure Windows autostart: %s", error)
            values = {**values, "queue_autostart": False}
        save_settings(values)
        # Период можно менять на ходу: будим поток, и следующее ожидание уже
        # будет с новым значением. Остальные изменения вступят в силу после
        # остановки/нового запуска, чтобы не изменить назначение текущего файла.
        if self.queue and self.queue.is_running:
            self.queue.config = replace(self.queue.config, interval_minutes=int(values["queue_interval_minutes"]))
            self.queue.trigger_now()

    def start(self) -> None:
        data = self.settings()
        if not self.is_configured(data):
            raise ValueError("Сначала выберите пять папок очереди.")
        if self.queue and self.queue.is_running:
            # Настройки уже сохранены выше; если очередь работает, не запускаем
            # повторную проверку второй раз. Это делает save_and_start ровно
            # одно действие, а не два подряд.
            return
        config = QueueConfig(
            incoming=Path(str(data["queue_input_dir"])),
            output=Path(str(data["queue_output_dir"])),
            processed=Path(str(data["queue_processed_dir"])),
            errors=Path(str(data["queue_errors_dir"])),
            sessions=Path(str(data["queue_sessions_dir"])),
            interval_minutes=int(data["queue_interval_minutes"]),
            test_mode=bool(data["queue_test_mode"]),
        )
        self.queue = TranscriptionQueue(config, status_callback=self._on_status)
        self.queue.start()

    def stop(self, cancel_current: bool = False) -> None:
        if self.queue:
            self.queue.stop(cancel_current)

    def check_now(self) -> bool:
        """Немедленно проверяет папки или запускает ранее остановленную очередь."""
        if self.queue and self.queue.is_running:
            return self.queue.trigger_now(force=True)
        self.start()
        assert self.queue is not None
        self.queue.trigger_now(force=True)
        return True

    def _on_status(self, status: QueueStatus) -> None:
        self.status = status
        self._status_callback(status)
