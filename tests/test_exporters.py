import tempfile
import unittest
from pathlib import Path

from src.exporters import output_path, write_transcript


class ExportersTests(unittest.TestCase):
    def test_output_path_replaces_audio_extension(self):
        self.assertEqual(output_path(Path("recording.mp3")), Path("transcription_recording.txt"))

    def test_test_output_path_is_clearly_marked(self):
        self.assertEqual(
            output_path(Path("recording.mp3"), is_test=True),
            Path("transcription_recording_первые_6_минут.txt"),
        )

    def test_write_transcript_creates_utf8_text(self):
        with tempfile.TemporaryDirectory() as directory:
            result = Path(directory) / "result.txt"
            write_transcript(result, [" Привет ", "", "мир"])
            self.assertEqual(result.read_text(encoding="utf-8-sig"), "Привет\nмир\n")
