import tempfile
import unittest
from pathlib import Path

from src.diarization import load_pipeline


class DiarizationTests(unittest.TestCase):
    def test_missing_model_has_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "not-installed"
            with self.assertRaisesRegex(RuntimeError, "download_diarization"):
                load_pipeline(missing)
