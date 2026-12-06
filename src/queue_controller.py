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
    def __init__(
        self,
        status_callback: Callable[[QueueStatus], None] | None = None,
        *,
        sessions_enabled: bool = True,
    ) -> None:
        self._status_callback = status_callback or (lambda _status: None)
        self.sessions_enabled = sessions_enabled
        self.queue: TranscriptionQueue | None = None
        self.status = QueueStatus()

    def settings(self) -> dict[str, str | bool | int]:
        return load_settings()

    def is_configured(self, settings: dict[str, str | bool | int] | None = None) -> bool:
        data = settings or self.settings()
        folders = ("queue_input_dir", "queue_output_dir", "queue_processed_dir", "queue_errors_dir")
        if self.sessions_enabled:
            folders += ("queue_sessions_dir",)
        return all(str(data[key]).strip() for key in folders)

    def save(self, values: dict[str, str | bool | int], *, wake: bool = True) -> None:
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
            if wake:
                self.queue.trigger_now()

    def start(self, *, force: bool = False) -> None:
        data = self.settings()
        if not self.is_configured(data):
            raise ValueError("Сначала выберите все папки очереди.")
        if self.queue and self.queue.is_running:
            return
        config = QueueConfig(
            incoming=Path(str(data["queue_input_dir"])),
            output=Path(str(data["queue_output_dir"])),
            processed=Path(str(data["queue_processed_dir"])),
            errors=Path(str(data["queue_errors_dir"])),
            sessions=Path(str(data["queue_sessions_dir"])) if self.sessions_enabled else None,
            sessions_enabled=self.sessions_enabled,
            interval_minutes=int(data["queue_interval_minutes"]),
            test_mode=bool(data["queue_test_mode"]),
        )
        self.queue = TranscriptionQueue(config, status_callback=self._on_status)
        self.queue.start(force=force)

    def stop(self, cancel_current: bool = False) -> None:
        if self.queue:
            self.queue.stop(cancel_current)

    def check_now(self) -> bool:
        """Немедленно проверяет папки или запускает ранее остановленную очередь."""
        if self.queue and self.queue.is_running:
            return self.queue.trigger_now(force=True)
        self.start(force=True)
        return True

    def _on_status(self, status: QueueStatus) -> None:
        self.status = status
        self._status_callback(status)
