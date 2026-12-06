"""Локальное распознавание речи через GigaAM."""

from __future__ import annotations

import hashlib
import logging
import json
import os
import ctypes
import shutil
import subprocess
import sys
import tempfile
import re
from http.client import HTTPException
from urllib.request import urlopen
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from src.exporters import output_path, write_transcript

ProgressCallback = Callable[[str, float | None], None]
TEST_DURATION_SECONDS = 6 * 60
OVERLAP_SECONDS = 2.0
TIMESTAMP_TOLERANCE_SECONDS = 0.5
GIGAAM_MODEL_NAME = "v3_rnnt"
GIGAAM_MODEL_URL = "https://cdn.chatwm.opensmodel.sberdevices.ru/GigaAM/v3_rnnt.ckpt"
GIGAAM_MODEL_SHA256 = "6b902433bfdc707c0995f3cb94f033bddc16bd5d0a1cf3bf0ff10d6b5e36ed12"
FUZZY_SIMILARITY_THRESHOLD = 0.72
HIGH_CONFIDENCE_THRESHOLD = 0.88
TOKEN_MATCH_THRESHOLD = 0.78
MAX_ALIGNMENT_WORDS = 30
BOUNDARY_DUPLICATE_TOLERANCE_SECONDS = 0.20


class TranscriptionCancelled(Exception):
    """Пользователь отменил текущую расшифровку."""


@dataclass(frozen=True)
class TimedWord:
    text: str
    start: float
    end: float


@dataclass(frozen=True)
class TimedTranscription:
    words: list[TimedWord]
    duration: float
    timestamps_available: bool


def find_media_tool(name: str) -> str | None:
    """Ищет FFmpeg из установщика, в PATH и в папке Windows Package Manager."""
    if getattr(sys, "frozen", False):
        bundled = Path(sys.executable).resolve().parent / "ffmpeg" / f"{name}.exe"
        if bundled.is_file():
            return str(bundled)
    found = shutil.which(name)
    if found:
        return found
    packages = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
    if packages.is_dir():
        matches = list(packages.glob(f"*FFmpeg*/*/bin/{name}.exe"))
        if not matches:
            matches = list(packages.glob(f"*FFmpeg*/**/{name}.exe"))
        if matches:
            return str(matches[0])
    return None


def gigaam_model_path() -> Path:
    return Path.home() / ".cache" / "gigaam" / f"{GIGAAM_MODEL_NAME}.ckpt"


def _valid_gigaam_model(path: Path) -> bool:
    try:
        with path.open("rb") as model:
            return hashlib.file_digest(model, "sha256").hexdigest() == GIGAAM_MODEL_SHA256
    except FileNotFoundError:
        return False


def prepare_gigaam_model(should_cancel: Callable[[], bool], report_progress: ProgressCallback) -> Path:
    """Скачивает модель во временный файл и публикует её после проверки."""
    path = gigaam_model_path()
    temporary_path = None
    try:
        if should_cancel():
            raise TranscriptionCancelled()
        if _valid_gigaam_model(path):
            return path

        report_progress("Скачивается GigaAM v3 RNNT (446 МБ)…", 0)
        logging.info("Downloading GigaAM model to %s", path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(GIGAAM_MODEL_URL, timeout=30) as response:
            total = int(response.headers.get("Content-Length", 0))
            downloaded, last_percent = 0, 0
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".part", delete=False) as temporary:
                temporary_path = Path(temporary.name)
                digest = hashlib.sha256()
                while True:
                    if should_cancel():
                        raise TranscriptionCancelled()
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    temporary.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)
                    if total:
                        percent = min(downloaded * 100 // total, 100)
                        if percent != last_percent:
                            report_progress(f"Скачивается GigaAM v3 RNNT… {percent}%", percent / 100)
                            last_percent = percent
        if digest.hexdigest() != GIGAAM_MODEL_SHA256:
            raise ValueError("Полученный файл модели неполный или повреждён.")
        if should_cancel():
            raise TranscriptionCancelled()
        try:
            temporary_path.replace(path)
        except PermissionError:
            # Другой процесс мог уже скачать модель и открыть её в Windows.
            if not _valid_gigaam_model(path):
                raise
        logging.info("GigaAM model is ready: %s", path)
        return path
    except (OSError, HTTPException, ValueError) as error:
        raise RuntimeError(
            "Не удалось скачать или проверить GigaAM. Проверьте интернет и свободное место "
            "на диске, затем попробуйте снова."
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def hidden_process_options() -> dict[str, int]:
    """Не даёт краткому окну FFmpeg отнять фокус у пользователя в Windows."""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def hide_gigaam_ffmpeg_windows(preprocess_module: ModuleType) -> None:
    """Скрывает FFmpeg, который GigaAM сам запускает для каждого фрагмента.

    GigaAM импортирует ``subprocess.run`` в свой модуль заранее. Поэтому
    настройки нашего собственного запуска FFmpeg на него не распространяются.
    Меняем только эту локальную функцию библиотеки, не трогая модель и её
    распознавание.
    """
    if os.name != "nt" or getattr(preprocess_module, "_local_transcriber_hidden_run", False):
        return
    original_run = preprocess_module.run

    def run_hidden(*args, **kwargs):
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        return original_run(*args, **kwargs)

    preprocess_module.run = run_hidden
    preprocess_module._local_transcriber_hidden_run = True


def prepare_windows_dlls() -> None:
    """Не даёт библиотеке распознавания случайно загрузить старые DLL Office."""
    if os.name != "nt":
        return
    logging.info("Preparing Windows C++ libraries")
    system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if system32.is_dir():
        os.add_dll_directory(str(system32))
        # Загружаем системную версию заранее. После этого Windows не сможет
        # подменить её одноимённой устаревшей DLL из Microsoft Office.
        for dll_name in ("VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "MSVCP140.dll", "MSVCP140_1.dll"):
            dll_path = system32 / dll_name
            if dll_path.is_file():
                ctypes.WinDLL(str(dll_path))
                logging.info("Loaded system DLL: %s", dll_path)

    # На некоторых компьютерах Office добавляет свои C++ DLL в PATH.
    # Они старее системных и могут аварийно завершить ctranslate2.
    path_parts = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(
        part for part in path_parts if "\\microsoft office\\root\\office16" not in part.lower()
    )
    logging.info("Removed Microsoft Office directory from DLL search path for this process")


def transcribe_file(
    audio_path: Path,
    should_cancel: Callable[[], bool],
    report_progress: ProgressCallback,
    test_first_six_minutes: bool = True,
) -> Path:
    """Расшифровывает один файл и возвращает путь к созданному TXT."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {audio_path}")
    try:
        prepare_windows_dlls()
    except ImportError as error:
        raise RuntimeError("Не установлены библиотеки программы. Запустите установку зависимостей.") from error

    return transcribe_with_gigaam(audio_path, should_cancel, report_progress, test_first_six_minutes)


def transcribe_timed_file(
    audio_path: Path,
    should_cancel: Callable[[], bool],
    report_progress: ProgressCallback,
    test_first_six_minutes: bool = True,
) -> TimedTranscription:
    """Возвращает слова с реальными временными метками для alignment."""
    if not audio_path.is_file():
        raise FileNotFoundError(f"Файл не найден: {audio_path}")
    prepare_windows_dlls()
    return recognize_with_gigaam(audio_path, should_cancel, report_progress, test_first_six_minutes)


def normalized_token(text: str) -> str:
    return re.sub(r"[^0-9a-zа-я]+", "", text.lower().replace("ё", "е"))


def token_similarity(left: str, right: str) -> float:
    """Похожесть двух слов: 1 — одинаковые, 0 — совсем разные."""
    left, right = normalized_token(left), normalized_token(right)
    if left == right:
        return 1.0
    if not left or not right:
        return 0.0
    # Локальная оценка на уровне слова: допускает «тебя» / «тебе» и
    # неточности распознавания, но не склеивает совершенно разные слова.
    from difflib import SequenceMatcher
    return SequenceMatcher(None, left, right).ratio()


def fuzzy_sequence_similarity(left: list[TimedWord], right: list[TimedWord]) -> float:
    """Нормированное edit-distance сопоставление двух коротких последовательностей."""
    if not left or not right:
        return 0.0
    rows, cols = len(left), len(right)
    table = [[0.0] * (cols + 1) for _ in range(rows + 1)]
    for row in range(rows + 1):
        table[row][0] = float(row)
    for col in range(cols + 1):
        table[0][col] = float(col)
    for row in range(1, rows + 1):
        for col in range(1, cols + 1):
            substitution = 1.0 - token_similarity(left[row - 1].text, right[col - 1].text)
            table[row][col] = min(
                table[row - 1][col] + 1.0,
                table[row][col - 1] + 1.0,
                table[row - 1][col - 1] + substitution,
            )
    token_score = max(0.0, 1.0 - table[rows][cols] / max(rows, cols))
    # ASR иногда по-разному делит одно произнесённое слово: «как-то» и
    # «как это». Сравнение цельной нормализованной фразы ловит такой случай.
    from difflib import SequenceMatcher
    left_phrase = "".join(normalized_token(word.text) for word in left)
    right_phrase = "".join(normalized_token(word.text) for word in right)
    phrase_score = SequenceMatcher(None, left_phrase, right_phrase).ratio()
    return max(token_score, phrase_score)


def align_overlap(left: list[TimedWord], right: list[TimedWord]) -> tuple[list[tuple[str, list[TimedWord], list[TimedWord]]], float]:
    """Монотонно сопоставляет слова двух гипотез, допуская группы 1↔2."""
    rows, cols = len(left), len(right)
    table: list[list[tuple[float, tuple[str, int, int] | None]]] = [[(0.0, None)] * (cols + 1) for _ in range(rows + 1)]
    for row in range(1, rows + 1):
        table[row][0] = (table[row - 1][0][0] - 1.0, ("left_only", 1, 0))
    for col in range(1, cols + 1):
        table[0][col] = (table[0][col - 1][0] - 1.0, ("right_only", 0, 1))
    for row in range(1, rows + 1):
        for col in range(1, cols + 1):
            candidates = [
                (table[row - 1][col][0] - 1.0, ("left_only", 1, 0)),
                (table[row][col - 1][0] - 1.0, ("right_only", 0, 1)),
            ]
            for left_count, right_count in ((1, 1), (1, 2), (2, 1)):
                if row < left_count or col < right_count:
                    continue
                similarity = fuzzy_sequence_similarity(left[row - left_count:row], right[col - right_count:col])
                if similarity >= TOKEN_MATCH_THRESHOLD:
                    candidates.append((table[row - left_count][col - right_count][0] + similarity, ("match", left_count, right_count)))
            table[row][col] = max(candidates, key=lambda item: item[0])

    result: list[tuple[str, list[TimedWord], list[TimedWord]]] = []
    row, col = rows, cols
    matched_score, matched_count = 0.0, 0
    while row or col:
        _score, operation = table[row][col]
        assert operation is not None
        name, left_count, right_count = operation
        left_group, right_group = left[row - left_count:row], right[col - right_count:col]
        if name == "match":
            matched_score += fuzzy_sequence_similarity(left_group, right_group)
            matched_count += 1
        result.append((name, left_group, right_group))
        row -= left_count
        col -= right_count
    return result[::-1], (matched_score / matched_count if matched_count else 0.0)


def boundary_duplicate_cleanup(
    previous_tail: list[TimedWord], current_prefix: list[TimedWord], overlap_start: float, overlap_end: float
) -> tuple[list[TimedWord], list[dict[str, object]]]:
    """Убирает только точный дубль на одной границе и с совпадающим временем."""
    maximum = min(5, len(previous_tail), len(current_prefix))
    for count in range(maximum, 0, -1):
        left, right = previous_tail[-count:], current_prefix[:count]
        if not all(
            normalized_token(old.text) == normalized_token(new.text)
            and abs(((old.start + old.end) - (new.start + new.end)) / 2) <= BOUNDARY_DUPLICATE_TOLERANCE_SECONDS
            and overlap_start - TIMESTAMP_TOLERANCE_SECONDS <= old.start <= overlap_end + TIMESTAMP_TOLERANCE_SECONDS
            and overlap_start - TIMESTAMP_TOLERANCE_SECONDS <= new.start <= overlap_end + TIMESTAMP_TOLERANCE_SECONDS
            for old, new in zip(left, right)
        ):
            continue
        removals = [
            {
                "token": new.text,
                "previous_timestamp": [round(old.start, 3), round(old.end, 3)],
                "current_timestamp": [round(new.start, 3), round(new.end, 3)],
                "similarity": 1.0,
                "reason": "exact_adjacent_duplicate_same_overlap",
            }
            for old, new in zip(left, right)
        ]
        return current_prefix[count:], removals
    return current_prefix, []


def reconcile_overlap(
    previous_words: list[TimedWord],
    current_words: list[TimedWord],
    overlap_start: float,
    overlap_end: float,
) -> tuple[list[TimedWord], dict[str, object]]:
    """Объединяет две гипотезы overlap, не удаляя слова только из одной из них."""
    previous_before = [word for word in previous_words if word.end < overlap_start - TIMESTAMP_TOLERANCE_SECONDS]
    previous_zone = [word for word in previous_words if word.end >= overlap_start - TIMESTAMP_TOLERANCE_SECONDS]
    current_zone = [word for word in current_words if word.start <= overlap_end + TIMESTAMP_TOLERANCE_SECONDS]
    previous_zone = previous_zone[-MAX_ALIGNMENT_WORDS:]
    current_zone = current_zone[:MAX_ALIGNMENT_WORDS]
    diagnostic: dict[str, object] = {
        "boundary_seconds": round(overlap_start, 3),
        "overlap": [round(overlap_start, 3), round(overlap_end, 3)],
        "previous_tail": " ".join(word.text for word in previous_zone),
        "current_head": " ".join(word.text for word in current_zone),
        "similarity": 0.0,
        "normalized_previous": [normalized_token(word.text) for word in previous_zone],
        "normalized_current": [normalized_token(word.text) for word in current_zone],
        "alignment": [],
        "duplicate_tokens": [],
        "boundary_cleanup": [],
        "kept_only_previous": [],
        "kept_only_current": [],
        "merged_text": "",
        "removed_tokens": 0,
        "decision": "kept_current_low_confidence",
    }
    if len(previous_zone) < 2 or len(current_zone) < 2:
        # Даже один «вдох вдох» может быть дублем на границе. Удаляем его
        # исключительно при почти одинаковом абсолютном времени.
        cleaned_current, removals = boundary_duplicate_cleanup(previous_zone, current_zone, overlap_start, overlap_end)
        if removals:
            current_after = current_words[len(current_zone):]
            diagnostic.update({
                "boundary_cleanup": removals,
                "duplicate_tokens": [item["token"] for item in removals],
                "removed_tokens": len(removals),
                "decision": "single_exact_boundary_duplicate_removed",
                "merged_text": " ".join(word.text for word in previous_zone + cleaned_current),
            })
            return previous_before + previous_zone + cleaned_current + current_after, diagnostic
        return previous_words + current_words, diagnostic

    alignment, similarity = align_overlap(previous_zone, current_zone)
    if similarity < FUZZY_SIMILARITY_THRESHOLD:
        return previous_words + current_words, diagnostic

    merged_zone: list[TimedWord] = []
    for operation, left_group, right_group in alignment:
        diagnostic["alignment"].append({
            "operation": operation,
            "previous": [word.text for word in left_group],
            "current": [word.text for word in right_group],
        })
        if operation == "match":
            # Обе версии говорят об одном времени. Берём уже стоящий в тексте
            # вариант A; это не может удалить слово, которого в A нет.
            merged_zone.extend(left_group)
            diagnostic["duplicate_tokens"].extend(word.text for word in right_group)
        elif operation == "left_only":
            merged_zone.extend(left_group)
            diagnostic["kept_only_previous"].extend(word.text for word in left_group)
        else:
            cleaned_group, removals = boundary_duplicate_cleanup(merged_zone, right_group, overlap_start, overlap_end)
            diagnostic["boundary_cleanup"].extend(removals)
            if removals:
                diagnostic["duplicate_tokens"].extend(item["token"] for item in removals)
            merged_zone.extend(cleaned_group)
            diagnostic["kept_only_current"].extend(word.text for word in cleaned_group)

    current_after = current_words[len(current_zone):]
    merged = previous_before + merged_zone + current_after
    diagnostic.update({
        "similarity": round(similarity, 3),
        "removed_tokens": len(diagnostic["duplicate_tokens"]),
        "decision": "merged_high_confidence" if similarity >= HIGH_CONFIDENCE_THRESHOLD else "merged_conservative",
        "merged_text": " ".join(word.text for word in merged_zone),
    })
    return merged, diagnostic


def transcribe_with_gigaam(
    audio_path: Path, should_cancel: Callable[[], bool], report_progress: ProgressCallback, test_first_six_minutes: bool
) -> Path:
    """Сохраняет обычный транскрипт в прежнем формате."""
    transcription = recognize_with_gigaam(
        audio_path, should_cancel, report_progress, test_first_six_minutes
    )
    result = output_path(audio_path, is_test=test_first_six_minutes)
    write_transcript(result, [" ".join(word.text for word in transcription.words)])
    logging.info("GigaAM transcript written to %s", result)
    return result


def recognize_with_gigaam(
    audio_path: Path, should_cancel: Callable[[], bool], report_progress: ProgressCallback, test_first_six_minutes: bool
) -> TimedTranscription:
    """Запускает GigaAM и возвращает склеенные слова с timestamps."""
    try:
        import gigaam
    except ModuleNotFoundError as error:
        if error.name == "torchaudio":
            raise RuntimeError(
                "Для GigaAM не установлена библиотека torchaudio. "
                "Запустите scripts\\setup.ps1 и дождитесь строки Done."
            ) from error
        raise RuntimeError("GigaAM не установлен. Запустите scripts\\setup.ps1 после обновления проекта.") from error
    # GigaAM запускает собственный FFmpeg при каждом model.transcribe().
    # Без этого патча Windows кратко показывает консоль и отнимает фокус.
    import gigaam.preprocess
    hide_gigaam_ffmpeg_windows(gigaam.preprocess)
    ffmpeg, ffprobe = find_media_tool("ffmpeg"), find_media_tool("ffprobe")
    if not ffmpeg or not ffprobe:
        raise RuntimeError("Не найден FFmpeg. Запустите scripts\\setup.ps1.")
    # Сам GigaAM тоже вызывает ffmpeg по имени, поэтому добавляем найденную
    # папку в PATH текущего процесса.
    ffmpeg_dir = str(Path(ffmpeg).parent)
    os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
    model_path = prepare_gigaam_model(should_cancel, report_progress)
    report_progress("Запускается GigaAM v3 RNNT…", None)
    logging.info("Loading GigaAM model v3_rnnt")
    model = gigaam.load_model(GIGAAM_MODEL_NAME, download_root=str(model_path.parent))
    limit = TEST_DURATION_SECONDS if test_first_six_minutes else None
    duration_command = [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)]
    duration = float(
        subprocess.check_output(
            duration_command,
            text=True,
            encoding="utf-8",
            **hidden_process_options(),
        ).strip()
    )
    duration = min(duration, limit) if limit else duration
    # Модель рассчитана на короткие фрагменты. Перекрытие в 2 секунды не
    # даёт потерять слова, которые попали на границу двух кусков.
    chunk_seconds, overlap_seconds = 20.0, OVERLAP_SECONDS
    stitched_words: list[TimedWord] = []
    timestamps_available = True
    with tempfile.TemporaryDirectory(prefix="local-transcriber-gigaam-") as temp:
        start = 0.0
        while start < duration:
            if should_cancel():
                raise TranscriptionCancelled()
            chunk_path = Path(temp) / f"{int(start * 1000):08d}.wav"
            subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-ss", str(start), "-t", str(min(chunk_seconds, duration - start)), "-i", str(audio_path), "-ar", "16000", "-ac", "1", str(chunk_path)],
                check=True,
                **hidden_process_options(),
            )
            recognized = model.transcribe(str(chunk_path), word_timestamps=True)
            raw_words = getattr(recognized, "words", None)
            if raw_words:
                current_words = [
                    TimedWord(str(word.text), start + float(word.start), start + float(word.end)) for word in raw_words
                ]
            else:
                # Этот путь не должен использоваться у v3 RNNT, но сохраняет
                # результат, если будущая версия модели не вернёт timestamps.
                current_words = [TimedWord(word, start, start) for word in str(recognized).split()]
                timestamps_available = False

            if stitched_words and raw_words:
                stitched_words, diagnostic = reconcile_overlap(stitched_words, current_words, start, min(start + overlap_seconds, duration))
                logging.info("GigaAM stitch: %s", json.dumps(diagnostic, ensure_ascii=False))
            else:
                if stitched_words:
                    logging.warning("GigaAM stitch skipped: word timestamps are unavailable")
                    stitched_words.extend(current_words)
                else:
                    stitched_words = current_words
            end = min(start + chunk_seconds, duration)
            processed_minutes = f"{end / 60:.2f}".replace(".", ",")
            report_progress(f"GigaAM: обработано {processed_minutes} мин.", None)
            start += chunk_seconds - overlap_seconds
    return TimedTranscription(stitched_words, duration, timestamps_available)
