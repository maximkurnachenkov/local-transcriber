"""Безопасная последовательная очередь локальной транскрибации."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from src.exporters import output_path
from src.transcription import TranscriptionCancelled, transcribe_file

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".mp4"}
READY_SECONDS = 60


@dataclass(frozen=True)
class QueueConfig:
    incoming: Path
    output: Path
    processed: Path
    errors: Path
    interval_minutes: int = 1
    test_mode: bool = False

    @property
    def working(self) -> Path:
        return self.incoming / "_В работе"


@dataclass
class QueueStatus:
    text: str = "Остановлен"
    current_file: Path | None = None


def unique_path(path: Path) -> Path:
    """Возвращает свободное имя, не перезаписывая уже созданный результат."""
    if not path.exists():
        return path
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
    number = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{stamp}_{number}{path.suffix}")
        number += 1
    return candidate


class TranscriptionQueue:
    """Проверяет папку по расписанию и никогда не обрабатывает два файла сразу."""

    def __init__(
        self,
        config: QueueConfig,
        transcribe: Callable[[Path, Callable[[], bool], Callable[[str, float | None], None], bool], Path] = transcribe_file,
        status_callback: Callable[[QueueStatus], None] | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.transcribe = transcribe
        self.status_callback = status_callback or (lambda _status: None)
        self.now = now
        self.status = QueueStatus()
        self._observed_sizes: dict[Path, tuple[int, float]] = {}
        self._stop = threading.Event()
        self._cancel_current = threading.Event()
        self._wake = threading.Event()
        self._force_scan = threading.Event()
        self._processing = threading.Event()
        self._thread: threading.Thread | None = None

    def validate(self) -> None:
        destinations = (self.config.incoming, self.config.output, self.config.processed, self.config.errors)
        if len({path.resolve() for path in destinations}) != len(destinations):
            raise ValueError("Для Входящих, Результатов, Транскрибированных и Ошибок нужны четыре разные папки.")
        for path in (self.config.incoming, self.config.output, self.config.processed, self.config.errors):
            if not str(path).strip():
                raise ValueError("Выберите все четыре папки очереди.")
            path.mkdir(parents=True, exist_ok=True)
        self.config.working.mkdir(parents=True, exist_ok=True)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self.validate()
        self._stop.clear()
        self._cancel_current.clear()
        self._thread = threading.Thread(target=self._run, name="transcription-queue", daemon=True)
        self._thread.start()

    @property
    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    @property
    def is_processing(self) -> bool:
        """True, пока текущий файл находится в обработке."""
        return self._processing.is_set()

    def stop(self, cancel_current: bool = False) -> None:
        """Останавливает очередь после текущего файла, не обрывая распознавание."""
        self._stop.set()
        if cancel_current:
            self._cancel_current.set()
        self._wake.set()
        self._set_status("Остановка после текущего файла…")

    def trigger_now(self, force: bool = False) -> bool:
        """Будит очередь для проверки, только если файл сейчас не распознаётся.

        ``force`` применяется только к явному пункту меню: он разрешает
        обработать уже найденный файл без дополнительного ожидания 60 секунд.
        Обычная фоновая проверка всё так же ждёт окончания копирования.
        """
        if self.is_processing:
            logging.info("Queue immediate check ignored while transcription is running")
            return False
        if force:
            self._force_scan.set()
        self._wake.set()
        return True

    def _set_status(self, text: str, current_file: Path | None = None) -> None:
        self.status = QueueStatus(text, current_file)
        self.status_callback(self.status)
        logging.info("Queue status: %s; file=%s", text, current_file)

    def _run(self) -> None:
        self.recover_working_files()
        while not self._stop.is_set():
            self._set_status("Проверка папки…")
            handled_file = False
            try:
                force = self._force_scan.is_set()
                self._force_scan.clear()
                handled_file = self.scan_once(force=force)
            except Exception:
                logging.exception("Queue scan failed")
                self._set_status("Ошибка проверки — подробности в журнале")
            if self._stop.is_set():
                break
            if handled_file:
                # После завершения одного файла сразу ищем следующий. Ожидание
                # нужно лишь когда очередь пуста или новый файл ещё копируется.
                continue
            self._set_status(f"Ожидание следующей проверки ({self.config.interval_minutes} мин.)")
            self._wake.wait(self.config.interval_minutes * 60)
            self._wake.clear()
        self._set_status("Остановлен")

    def recover_working_files(self) -> None:
        """После перезапуска возвращает незаконченные исходники во входящую папку."""
        if not self.config.working.exists():
            return
        for source in self.config.working.rglob("*"):
            if not source.is_file() or source.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            relative = source.relative_to(self.config.working)
            destination = unique_path(self.config.incoming / relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(destination))
            logging.warning("Recovered unfinished queue file: %s", destination)

    def scan_once(self, force: bool = False) -> bool:
        """Обрабатывает один файл и сообщает, был ли он найден."""
        self.validate()
        candidate = next((path for path in self._candidates() if force or self._is_ready(path)), None)
        if candidate is None:
            self._cleanup_empty_incoming_directories()
            self._set_status("Очередь пуста")
            return False
        try:
            self._process(candidate)
        finally:
            self._cleanup_empty_incoming_directories()
        return True

    def _cleanup_empty_incoming_directories(self) -> None:
        """Удаляет пустые подпапки во «Входящих», сохраняя служебную папку."""
        if not self.config.incoming.is_dir():
            return
        directories = sorted(
            (path for path in self.config.incoming.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        )
        for directory in directories:
            if directory == self.config.working or self.config.working in directory.parents:
                continue
            try:
                directory.rmdir()
                logging.info("Removed empty incoming directory: %s", directory)
            except OSError:
                # Папка не пуста либо в неё успели положить файл — оставляем её.
                continue

    def _candidates(self) -> list[Path]:
        paths = [
            path for path in self.config.incoming.rglob("*")
            if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS and self.config.working not in path.parents
        ]
        return sorted(paths, key=lambda path: path.stat().st_mtime)

    def _is_ready(self, path: Path) -> bool:
        size = path.stat().st_size
        previous = self._observed_sizes.get(path)
        current_time = self.now()
        if previous is None or previous[0] != size:
            self._observed_sizes[path] = (size, current_time)
            return False
        return current_time - previous[1] >= READY_SECONDS

    def _process(self, incoming_file: Path) -> None:
        self._processing.set()
        try:
            relative = incoming_file.relative_to(self.config.incoming)
            working_file = self.config.working / relative
            working_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(incoming_file), str(working_file))
            self._observed_sizes.pop(incoming_file, None)
            self._set_status("Транскрибируется", working_file)
            last_error: Exception | None = None
            for attempt in (1, 2):
                try:
                    result = self.transcribe(working_file, self._cancel_current.is_set, self._progress, self.config.test_mode)
                    if not result.is_file() or result.stat().st_size == 0:
                        raise RuntimeError("TXT-файл не был создан или оказался пустым.")
                    self._finish_success(working_file, result, relative)
                    return
                except TranscriptionCancelled:
                    # При выходе приложения пользовательский исходник не теряется:
                    # возвращаем его во «Входящие» и не считаем это ошибкой.
                    destination = unique_path(self.config.incoming / relative)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if working_file.exists():
                        shutil.move(str(working_file), str(destination))
                    self._set_status("Обработка отменена", destination)
                    return
                except Exception as error:
                    last_error = error
                    logging.exception("Queue attempt %s failed for %s", attempt, working_file)
            assert last_error is not None
            self._finish_error(working_file, relative, last_error)
        finally:
            self._processing.clear()

    def _progress(self, text: str, _fraction: float | None) -> None:
        self._set_status(text, self.status.current_file)

    def _finish_success(self, working_file: Path, transcript: Path, relative: Path) -> None:
        transcript_relative = relative.parent / output_path(relative, self.config.test_mode).name
        transcript_target = unique_path(self.config.output / transcript_relative)
        processed_target = unique_path(self.config.processed / relative)
        transcript_target.parent.mkdir(parents=True, exist_ok=True)
        processed_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(transcript), str(transcript_target))
        shutil.move(str(working_file), str(processed_target))
        self._set_status("Файл готов", processed_target)
        logging.info("Queue completed: transcript=%s source=%s", transcript_target, processed_target)

    def _finish_error(self, working_file: Path, relative: Path, error: Exception) -> None:
        target = unique_path(self.config.errors / relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        if working_file.exists():
            shutil.move(str(working_file), str(target))
        error_file = target.with_name(f"{target.name}.error.txt")
        error_file.write_text(f"Не удалось транскрибировать файл после двух попыток.\n\n{error}\n", encoding="utf-8")
        self._set_status("Файл перенесён в «Ошибки»", target)
        logging.error("Queue moved failed file to errors: %s", target)
