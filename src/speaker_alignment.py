"""Совмещение слов GigaAM с временной линией говорящих."""

from __future__ import annotations

from dataclasses import dataclass

from src.transcription import TimedWord


@dataclass(frozen=True)
class DiarizationSegment:
    speaker: str
    start: float
    end: float


@dataclass(frozen=True)
class SpeakerTurn:
    speaker: str
    start: float
    end: float
    text: str


def _overlap(word: TimedWord, segment: DiarizationSegment) -> float:
    return max(0.0, min(word.end, segment.end) - max(word.start, segment.start))


def _speaker_for_word(word: TimedWord, segments: list[DiarizationSegment]) -> str | None:
    if not segments:
        return None
    best = max(segments, key=lambda segment: _overlap(word, segment))
    if _overlap(word, best) > 0:
        return best.speaker
    # На паузе или на неточной границе ASR выбираем ближайший голос.
    midpoint = (word.start + word.end) / 2
    nearest = min(
        segments,
        key=lambda segment: min(abs(midpoint - segment.start), abs(midpoint - segment.end)),
    )
    return nearest.speaker


def align_words_to_speakers(
    words: list[TimedWord], segments: list[DiarizationSegment]
) -> list[SpeakerTurn]:
    """Назначает слово по максимальному пересечению и объединяет соседей."""
    timeline = sorted(segments, key=lambda segment: (segment.start, segment.end))
    turns: list[SpeakerTurn] = []
    cursor = 0
    for word in words:
        # Exclusive diarization не содержит пересечений. Указатель движется
        # только вперёд, поэтому длинная запись обрабатывается линейно, а не
        # сравнением каждого слова со всеми тысячами сегментов.
        while cursor + 1 < len(timeline) and timeline[cursor].end <= word.start:
            cursor += 1
        nearby: list[DiarizationSegment] = []
        index = max(0, cursor - 1)
        while index < len(timeline) and timeline[index].start < word.end:
            nearby.append(timeline[index])
            index += 1
        if not nearby and timeline:
            nearby = timeline[max(0, cursor - 1):min(len(timeline), cursor + 2)]
        speaker = _speaker_for_word(word, nearby)
        if speaker is None or not word.text.strip():
            continue
        if turns and turns[-1].speaker == speaker:
            previous = turns[-1]
            turns[-1] = SpeakerTurn(
                speaker=speaker,
                start=previous.start,
                end=max(previous.end, word.end),
                text=f"{previous.text} {word.text.strip()}",
            )
        else:
            turns.append(SpeakerTurn(speaker, word.start, word.end, word.text.strip()))
    return turns


def format_speaker_turns(turns: list[SpeakerTurn]) -> list[str]:
    return [f"{turn.speaker}: {turn.text}" for turn in turns]
