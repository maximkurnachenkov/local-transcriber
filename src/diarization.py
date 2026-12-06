"""Локальная диаризация ровно двух говорящих через Pyannote."""

from __future__ import annotations

import os
import logging
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from src.speaker_alignment import DiarizationSegment
from src.transcription import ProgressCallback, TranscriptionCancelled, find_media_tool, hidden_process_options

MODEL_FOLDER_NAME = "speaker-diarization-community-1"
COMMUNITY_MODEL_FILES = (
    "config.yaml",
    "embedding/pytorch_model.bin",
    "segmentation/pytorch_model.bin",
    "plda/plda.npz",
    "plda/xvec_transform.npz",
)
_pipeline: Any | None = None
_pipeline_path: Path | None = None


def default_model_path() -> Path:
    configured = os.environ.get("LOCAL_TRANSCRIBER_DIARIZATION_MODEL", "").strip()
    if configured:
        return Path(configured)
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LocalTranscriber" / "models"
    return base / MODEL_FOLDER_NAME


def load_pipeline(model_path: Path | None = None):
    """Загружает локальную модель один раз и при возможности переносит на GPU."""
    global _pipeline, _pipeline_path
    # Даже необязательная анонимная телеметрия отключена. HF Hub также
    # принудительно работает offline: приложение не должно обращаться в сеть.
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    path = (model_path or default_model_path()).resolve()
    files = ("config.yaml",) if model_path or os.environ.get("LOCAL_TRANSCRIBER_DIARIZATION_MODEL", "").strip() else COMMUNITY_MODEL_FILES
    install_hint = (
        "Откройте «Скачать модель разделения голосов» в меню «Пуск»."
        if getattr(sys, "frozen", False)
        else "Запустите scripts\\download_diarization.ps1."
    )
    if any(not (path / name).is_file() or (path / name).stat().st_size == 0 for name in files):
        raise RuntimeError(
            f"Локальная модель разделения говорящих отсутствует или скачана не полностью. {install_hint}"
        )
    if _pipeline is not None and _pipeline_path == path:
        return _pipeline
    try:
        import torch
        from pyannote.audio import Pipeline
    except (ImportError, OSError) as error:
        raise RuntimeError(
            "Не удалось запустить Pyannote. Выполните scripts\\setup.ps1, "
            "затем scripts\\download_diarization.ps1."
        ) from error
    try:
        pipeline = Pipeline.from_pretrained(str(path))
        if torch.cuda.is_available():
            try:
                pipeline.to(torch.device("cuda"))
            except Exception:
                # Неисправный/несовместимый CUDA-драйвер не должен лишать
                # пользователя более медленного, но рабочего CPU-варианта.
                logging.exception("Could not move Pyannote to GPU; using CPU")
                pipeline = Pipeline.from_pretrained(str(path))
    except Exception as error:
        raise RuntimeError(
            f"Локальная модель Pyannote повреждена или несовместима: {path}. {install_hint}"
        ) from error
    _pipeline, _pipeline_path = pipeline, path
    return pipeline


def _segments(annotation) -> list[DiarizationSegment]:
    if hasattr(annotation, "itertracks"):
        items = ((turn, speaker) for turn, _track, speaker in annotation.itertracks(yield_label=True))
    else:
        items = iter(annotation)
    return [
        DiarizationSegment(str(speaker), float(turn.start), float(turn.end))
        for turn, speaker in items
    ]


def diarize_file(
    audio_path: Path,
    should_cancel: Callable[[], bool],
    report_progress: ProgressCallback,
    duration_limit: float | None = None,
    num_speakers: int = 2,
) -> list[DiarizationSegment]:
    """Подготавливает тот же диапазон аудио и запускает локальную модель."""
    if should_cancel():
        raise TranscriptionCancelled()
    ffmpeg = find_media_tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Не найден FFmpeg. Запустите scripts\\setup.ps1.")
    pipeline = load_pipeline()
    report_progress("Pyannote: разделение двух говорящих…", None)
    with tempfile.TemporaryDirectory(prefix="local-transcriber-diarization-") as temp:
        prepared = Path(temp) / "session.wav"
        command = [ffmpeg, "-y", "-v", "error", "-i", str(audio_path)]
        if duration_limit is not None:
            command.extend(["-t", str(duration_limit)])
        command.extend(["-ar", "16000", "-ac", "1", str(prepared)])
        subprocess.run(command, check=True, **hidden_process_options())
        output = pipeline(str(prepared), num_speakers=num_speakers)
    if should_cancel():
        raise TranscriptionCancelled()
    exclusive = getattr(output, "exclusive_speaker_diarization", None)
    if exclusive is None:
        raise RuntimeError(
            "Модель Pyannote не вернула exclusive speaker diarization. "
            "Установите pyannote.audio 4.x и заново скачайте community-1."
        )
    return _segments(exclusive)
