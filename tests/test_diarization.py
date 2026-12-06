import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.diarization import load_pipeline


class DiarizationTests(unittest.TestCase):
    def test_config_alone_is_not_an_installed_community_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)
            (model / "config.yaml").write_text("pipeline: {}", encoding="utf-8")
            with patch("src.diarization.default_model_path", return_value=model):
                with self.assertRaisesRegex(RuntimeError, "скачана не полностью"):
                    load_pipeline()

    def test_missing_model_has_clear_error(self):
        with tempfile.TemporaryDirectory() as directory:
            missing = Path(directory) / "not-installed"
            with self.assertRaisesRegex(RuntimeError, "download_diarization"):
                load_pipeline(missing)
