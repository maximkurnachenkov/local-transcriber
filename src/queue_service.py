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
from src.processing import ProcessingProfile, process_file
from src.transcription import TranscriptionCancelled

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".mp4", ".wmv"}
READY_SECONDS = 60


@dataclass(frozen=True)
class QueueConfig:
    incoming: Path
    output: Path
    processed: Path
    errors: Path
    interval_minutes: int = 1
    test_mode: bool = False
    sessions: Path | None = None
    sessions_enabled: bool = True

    @property
    def working(self) -> Path:
        return self.incoming / "_В работе"

    @property
    def sessions_root(self) -> Path:
        return self.sessions or self.incoming.parent / "Сессии"

    @property
    def sessions_working(self) -> Path:
        return self.sessions_root / "_В работе"


@dataclass(frozen=True)
class ProcessingJob:
    source: Path
    source_root: Path
    profile: ProcessingProfile

    @property
    def working_root(self) -> Path:
        return self.source_root / "_В работе"

    @property
    def relative(self) -> Path:
        return self.source.relative_to(self.source_root)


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
        process: Callable[[Path, ProcessingProfile, Callable[[], bool], Callable[[str, float | None], None], bool], Path] = process_file,
        status_callback: Callable[[QueueStatus], None] | None = None,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.process = process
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
        destinations = (
            self.config.incoming,
            self.config.output,
            self.config.processed,
            self.config.errors,
        )
        if self.config.sessions_enabled:
            destinations += (self.config.sessions_root,)
        resolved = [path.resolve() for path in destinations]
        if any(
            left == right or left in right.parents or right in left.parents
            for index, left in enumerate(resolved)
            for right in resolved[index + 1:]
        ):
            count = "пять" if self.config.sessions_enabled else "четыре"
            raise ValueError(f"Для очереди нужны {count} разных папок.")
        for path in destinations:
            if not str(path).strip():
                raise ValueError("Выберите все пять папок очереди.")
            path.mkdir(parents=True, exist_ok=True)
        self.config.working.mkdir(parents=True, exist_ok=True)
        if self.config.sessions_enabled:
            self.config.sessions_working.mkdir(parents=True, exist_ok=True)

    def start(self, *, force: bool = False) -> None:
        if self._thread and self._thread.is_alive():
            return
        self.validate()
        self._stop.clear()
        self._cancel_current.clear()
        self._wake.clear()
        if force:
            self._force_scan.set()
        else:
            self._force_scan.clear()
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

        ``force`` применяется только к явной команде пользователя: она разрешает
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
                if force:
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
        for source_root, working_root, _profile in self._inputs():
            if not working_root.exists():
                continue
            for source in working_root.rglob("*"):
                if not source.is_file() or source.suffix.lower() not in SUPPORTED_EXTENSIONS:
                    continue
                relative = source.relative_to(working_root)
                destination = unique_path(source_root / relative)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(destination))
                logging.warning("Recovered unfinished queue file: %s", destination)

    def scan_once(self, force: bool = False) -> bool:
        """Обрабатывает один файл и сообщает, был ли он найден."""
        self.validate()
        candidate = next((job for job in self._candidates() if force or self._is_ready(job.source)), None)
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
        for source_root, working_root, _profile in self._inputs():
            if not source_root.is_dir():
                continue
            directories = sorted(
                (path for path in source_root.rglob("*") if path.is_dir()),
                key=lambda path: len(path.parts),
                reverse=True,
            )
            for directory in directories:
                if directory == working_root or working_root in directory.parents:
                    continue
                try:
                    directory.rmdir()
                    logging.info("Removed empty incoming directory: %s", directory)
                except OSError:
                    continue

    def _inputs(self) -> tuple[tuple[Path, Path, ProcessingProfile], ...]:
        inputs = ((self.config.incoming, self.config.working, ProcessingProfile.STANDARD),)
        if self.config.sessions_enabled:
            inputs += ((self.config.sessions_root, self.config.sessions_working, ProcessingProfile.SESSION_2SPEAKER),)
        return inputs

    def _candidates(self) -> list[ProcessingJob]:
        jobs: list[ProcessingJob] = []
        for root, working, profile in self._inputs():
            jobs.extend(
                ProcessingJob(path, root, profile)
                for path in root.rglob("*")
                if path.is_file()
                and path.suffix.lower() in SUPPORTED_EXTENSIONS
                and working not in path.parents
            )
        return sorted(jobs, key=lambda job: job.source.stat().st_mtime)

    def _is_ready(self, path: Path) -> bool:
        size = path.stat().st_size
        previous = self._observed_sizes.get(path)
        current_time = self.now()
        if previous is None or previous[0] != size:
            self._observed_sizes[path] = (size, current_time)
            return False
        return current_time - previous[1] >= READY_SECONDS

    def _process(self, job: ProcessingJob) -> None:
        self._processing.set()
        try:
            incoming_file = job.source
            relative = job.relative
            working_file = job.working_root / relative
            working_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(incoming_file), str(working_file))
            self._observed_sizes.pop(incoming_file, None)
            self._set_status("Транскрибируется", working_file)
            last_error: Exception | None = None
            for attempt in (1, 2):
                try:
                    result = self.process(
                        working_file,
                        job.profile,
                        self._cancel_current.is_set,
                        self._progress,
                        self.config.test_mode,
                    )
                    if not result.is_file() or result.stat().st_size == 0:
                        raise RuntimeError("TXT-файл не был создан или оказался пустым.")
                    self._finish_success(working_file, result, relative)
                    return
                except TranscriptionCancelled:
                    # При выходе приложения пользовательский исходник не теряется:
                    # возвращаем его в исходный входной каталог и не считаем это ошибкой.
                    destination = unique_path(job.source_root / relative)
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
