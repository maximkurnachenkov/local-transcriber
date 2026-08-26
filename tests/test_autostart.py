import sys
import unittest
from pathlib import Path

from src.autostart import startup_command


class AutostartTests(unittest.TestCase):
    def test_source_autostart_uses_the_quiet_launcher(self):
        if getattr(sys, "frozen", False):
            self.skipTest("Проверка относится к запуску из исходников")

        command = startup_command()

        self.assertIn("wscript.exe", command.lower())
        self.assertIn("Запуск очереди при входе Windows.vbs", command)
        launcher = Path(__file__).resolve().parents[1] / "Запуск очереди при входе Windows.vbs"
        self.assertTrue(launcher.is_file())
