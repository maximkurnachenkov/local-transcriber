import unittest

from src.speaker_alignment import DiarizationSegment, align_words_to_speakers, format_speaker_turns
from src.transcription import TimedWord


class SpeakerAlignmentTests(unittest.TestCase):
    def test_assigns_words_by_largest_time_overlap(self):
        words = [TimedWord("Добрый", 0.2, 0.7), TimedWord("день", 0.7, 1.0), TimedWord("Привет", 1.3, 1.8)]
        timeline = [
            DiarizationSegment("SPEAKER_00", 0.0, 1.1),
            DiarizationSegment("SPEAKER_01", 1.1, 2.0),
        ]

        turns = align_words_to_speakers(words, timeline)

        self.assertEqual(format_speaker_turns(turns), ["SPEAKER_00: Добрый день", "SPEAKER_01: Привет"])

    def test_merges_non_contiguous_diarization_segments_without_real_speaker_change(self):
        words = [TimedWord("Да", 0.1, 0.4), TimedWord("конечно", 0.8, 1.2)]
        timeline = [
            DiarizationSegment("SPEAKER_00", 0.0, 0.5),
            DiarizationSegment("SPEAKER_00", 0.7, 1.4),
        ]

        turns = align_words_to_speakers(words, timeline)

        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0].text, "Да конечно")
