import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from src.queue_service import QueueStatus
from src.queue_ui import QueueSettingsWindow


class FakeStatus:
    def __init__(self):
        self.values = []

    def set(self, value):
        self.values.append(value)


class FakeWindow:
    def __init__(self):
        self.callbacks = []

    def winfo_exists(self):
        return True

    def after(self, delay, callback):
        self.callbacks.append((delay, callback))


class FakeVariable:
    def __init__(self):
        self.value = ""

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


class QueueSettingsWindowTests(unittest.TestCase):
    def make_window(self, status):
        window = QueueSettingsWindow.__new__(QueueSettingsWindow)
        window.controller = type("Controller", (), {"status": status})()
        window.status = FakeStatus()
        window.window = FakeWindow()
        window._shown_status = None
        return window

    def test_refresh_status_only_changes_label_when_text_changed(self):
        settings = self.make_window(QueueStatus("Ожидание следующей проверки (1 мин.)"))

        settings.refresh_status()
        settings.refresh_status()

        self.assertEqual(settings.status.values, ["Ожидание следующей проверки (1 мин.)"])
        self.assertEqual([delay for delay, _callback in settings.window.callbacks], [1000, 1000])

    def test_status_text_includes_current_file_name(self):
        settings = self.make_window(QueueStatus("Транскрибируется", Path("C:/work/lesson.mp3")))

        self.assertEqual(settings.status_text(), "Транскрибируется\nlesson.mp3")

    def test_update_status_does_not_use_a_temporary_message(self):
        settings = self.make_window(QueueStatus("Очередь пуста"))

        settings.update_status()

        self.assertEqual(settings.status.values, ["Очередь пуста"])

    def test_base_folder_creates_sessions_with_shared_output_folders(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            window = QueueSettingsWindow.__new__(QueueSettingsWindow)
            window.window = object()
            window.base_dir = FakeVariable()
            window.paths = {
                key: FakeVariable()
                for key in (
                    "queue_input_dir",
                    "queue_sessions_dir",
                    "queue_output_dir",
                    "queue_processed_dir",
                    "queue_errors_dir",
                )
            }
            with patch("src.queue_ui.filedialog.askdirectory", return_value=str(base)):
                window.choose_base_folder()

            self.assertEqual(window.paths["queue_sessions_dir"].get(), str(base / "Сессии"))
            for name in ("Входящие", "Сессии", "Результаты", "Транскрибированные", "Ошибки"):
                self.assertTrue((base / name).is_dir())
