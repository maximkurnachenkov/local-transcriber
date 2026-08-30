import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.processing import ProcessingProfile, process_file
from src.speaker_alignment import DiarizationSegment
from src.transcription import TEST_DURATION_SECONDS, TimedTranscription, TimedWord


class ProcessingTests(unittest.TestCase):
    def test_standard_uses_existing_transcriber_without_speaker_labels(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "ordinary.wav"
            source.write_bytes(b"audio")
            expected = source.with_suffix(".txt")
            expected.write_text("обычный текст", encoding="utf-8")
            with patch("src.processing.transcribe_file", return_value=expected) as transcribe:
                result = process_file(source, ProcessingProfile.STANDARD, lambda: False, lambda *_: None, False)

            self.assertEqual(result, expected)
            self.assertNotIn("SPEAKER_", result.read_text(encoding="utf-8"))
            transcribe.assert_called_once()

    def test_session_uses_two_speakers_and_same_six_minute_range(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "session.wav"
            source.write_bytes(b"audio")
            timed = TimedTranscription([TimedWord("Здравствуйте", 0.1, 0.8)], 360.0, True)
            with patch("src.processing.transcribe_timed_file", return_value=timed) as transcribe, patch(
                "src.processing.diarize_file",
                return_value=[DiarizationSegment("SPEAKER_00", 0.0, 1.0)],
            ) as diarize:
                result = process_file(source, ProcessingProfile.SESSION_2SPEAKER, lambda: False, lambda *_: None, True)

            self.assertIn("SPEAKER_00: Здравствуйте", result.read_text(encoding="utf-8-sig"))
            self.assertTrue(transcribe.call_args.args[3])
            self.assertEqual(diarize.call_args.kwargs["num_speakers"], 2)
            self.assertEqual(diarize.call_args.kwargs["duration_limit"], TEST_DURATION_SECONDS)

    def test_session_refuses_missing_gigaam_timestamps(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "session.wav"
            source.write_bytes(b"audio")
            timed = TimedTranscription([TimedWord("текст", 0.0, 0.0)], 1.0, False)
            with patch("src.processing.transcribe_timed_file", return_value=timed):
                with self.assertRaisesRegex(RuntimeError, "временные метки"):
                    process_file(source, ProcessingProfile.SESSION_2SPEAKER, lambda: False, lambda *_: None, False)
