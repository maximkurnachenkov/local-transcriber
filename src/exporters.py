"""Сохранение результата расшифровки."""

from __future__ import annotations

from pathlib import Path


def output_path(audio_path: Path, is_test: bool = False) -> Path:
    """Возвращает имя TXT-файла рядом с исходной записью."""
    suffix = "_первые_6_минут" if is_test else ""
    return audio_path.with_name(f"transcription_{audio_path.stem}{suffix}.txt")


def write_transcript(path: Path, parts: list[str]) -> None:
    """Сохраняет непустые фрагменты речи в UTF-8 с BOM для Блокнота Windows."""
    text = "\n".join(part.strip() for part in parts if part.strip()).strip()
    path.write_text(text + ("\n" if text else ""), encoding="utf-8-sig")
