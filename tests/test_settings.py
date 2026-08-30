import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.settings import load_settings


class SettingsTests(unittest.TestCase):
    def test_old_settings_get_sessions_folder_next_to_incoming(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(json.dumps({"queue_input_dir": str(Path(directory) / "Входящие")}), encoding="utf-8")
            with patch("src.settings.settings_path", return_value=path):
                settings = load_settings()

            self.assertEqual(settings["queue_sessions_dir"], str(Path(directory) / "Сессии"))
