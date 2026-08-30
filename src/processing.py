"""Профили обработки файлов из общей очереди."""

from __future__ import annotations

from collections.abc import Callable
from enum import Enum
from pathlib import Path

from src.diarization import diarize_file
from src.exporters import output_path, write_transcript
from src.speaker_alignment import align_words_to_speakers, format_speaker_turns
from src.transcription import ProgressCallback, TEST_DURATION_SECONDS, transcribe_file, transcribe_timed_file


class ProcessingProfile(str, Enum):
    STANDARD = "STANDARD"
    SESSION_2SPEAKER = "SESSION_2SPEAKER"


def process_file(
    audio_path: Path,
    profile: ProcessingProfile,
    should_cancel: Callable[[], bool],
    report_progress: ProgressCallback,
    test_first_six_minutes: bool,
) -> Path:
    """Выбирает один из двух независимых способов обработки."""
    if profile is ProcessingProfile.STANDARD:
        return transcribe_file(audio_path, should_cancel, report_progress, test_first_six_minutes)

    transcription = transcribe_timed_file(
        audio_path, should_cancel, report_progress, test_first_six_minutes
    )
    if not transcription.timestamps_available:
        raise RuntimeError(
            "GigaAM не вернул временные метки слов. Без них нельзя надёжно "
            "разделить текст сессии по говорящим."
        )
    diarization = diarize_file(
        audio_path,
        should_cancel,
        report_progress,
        duration_limit=TEST_DURATION_SECONDS if test_first_six_minutes else None,
        num_speakers=2,
    )
    turns = align_words_to_speakers(transcription.words, diarization)
    if not turns:
        raise RuntimeError("В записи не удалось найти речь для разделения по говорящим.")
    result = output_path(audio_path, is_test=test_first_six_minutes)
    write_transcript(result, ["\n\n".join(format_speaker_turns(turns))])
    return result
