import unittest
import tempfile
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

from src.queue_controller import QueueController
from src.queue_service import QueueConfig, QueueStatus, TranscriptionQueue
from src.settings import DEFAULT_SETTINGS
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

    def test_save_and_start_processes_waiting_file_immediately(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = {
                f"queue_{folder}_dir": str(root / folder)
                for folder in ("input", "sessions", "output", "processed", "errors")
            }
            values = {**DEFAULT_SETTINGS, **paths}
            source = Path(paths["queue_input_dir"]) / "lesson.wav"
            source.parent.mkdir()
            source.write_bytes(b"audio")
            ready = Event()

            def transcribe(audio, *_args):
                result = audio.with_suffix(".txt")
                result.write_text("Готово", encoding="utf-8")
                return result

            def on_status(status):
                if status.text == "Файл готов":
                    ready.set()

            controller = QueueController(on_status)
            controller.settings = Mock(return_value=values)
            window = self.make_window(QueueStatus())
            window.controller = controller
            window.paths = paths
            window.values = Mock(return_value=values)
            with (
                patch("src.queue_controller.save_settings"),
                patch("src.queue_controller.set_autostart"),
                patch(
                    "src.queue_controller.TranscriptionQueue",
                    side_effect=lambda config, status_callback: TranscriptionQueue(
                        config, process=transcribe, status_callback=status_callback, now=lambda: 0
                    ),
                ),
                patch("src.queue_ui.messagebox.showerror") as show_error,
            ):
                try:
                    window.save_and_start()
                    show_error.assert_not_called()
                    self.assertTrue(ready.wait(2), "Очередь должна обработать файл без ожидания по расписанию")
                    self.assertTrue((Path(paths["queue_processed_dir"]) / source.name).is_file())
                finally:
                    controller.stop()
                    if controller.queue and controller.queue._thread:
                        controller.queue._thread.join(timeout=2)

    def test_save_and_start_wakes_running_queue_once_with_forced_check(self):
        controller = QueueController()
        controller.queue = Mock(is_running=True)
        window = self.make_window(QueueStatus())
        window.controller = controller
        window.paths = {"queue_input_dir": "in"}
        window.values = Mock(return_value={"queue_input_dir": "in", "queue_interval_minutes": 5})
        controller.queue.config = QueueConfig(Path("in"), Path("out"), Path("processed"), Path("errors"))
        with patch("src.queue_controller.save_settings"), patch("src.queue_controller.set_autostart"):
            window.save_and_start()
        controller.queue.trigger_now.assert_called_once_with(force=True)
        self.assertEqual(controller.queue.config.interval_minutes, 5)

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
