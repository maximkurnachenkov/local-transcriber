import unittest
from pathlib import Path


class SetupScriptsTests(unittest.TestCase):
    def test_setup_installs_diarization_unless_explicitly_skipped(self):
        text = Path("scripts/setup.ps1").read_text(encoding="utf-8")
        self.assertIn("[switch]$SkipDiarization", text)
        self.assertIn('if (-not $SkipDiarization)', text)
        self.assertIn('download_diarization.ps1', text)

    def test_download_script_is_windows_powershell_safe_ascii(self):
        content = Path("scripts/download_diarization.ps1").read_bytes()
        self.assertTrue(all(byte < 128 for byte in content))

    def test_download_script_uses_visible_token_input(self):
        text = Path("scripts/download_diarization.ps1").read_text(encoding="ascii")
        self.assertIn('Read-Host "Hugging Face token"', text)
        self.assertIn('auth login --token $Token --force', text)
        self.assertNotIn('auth login\n', text)

    def test_release_build_does_not_prompt_for_hugging_face(self):
        text = Path("scripts/build.ps1").read_text(encoding="utf-8")
        self.assertIn("-ForRelease -SkipDiarization", text)
