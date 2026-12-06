import tempfile
import unittest
from pathlib import Path

from src.exporters import output_path
from src.processing import ProcessingProfile
from src.queue_service import QueueConfig, TranscriptionQueue, unique_path
from src.transcription import TranscriptionCancelled


class QueueTests(unittest.TestCase):
    def make_queue(self, root: Path, transcribe, clock: list[float]) -> TranscriptionQueue:
        return TranscriptionQueue(
            QueueConfig(root / "incoming", root / "output", root / "processed", root / "errors", test_mode=True),
            process=transcribe,
            now=lambda: clock[0],
        )

    @staticmethod
    def successful_transcribe(source: Path, _profile, _cancel, _progress, test_mode: bool) -> Path:
        result = source.with_name(output_path(source, test_mode).name)
        result.write_text("готовый текст", encoding="utf-8")
        return result

    def test_waits_until_file_size_has_been_stable_for_a_minute(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = [0.0]
            queue = self.make_queue(root, self.successful_transcribe, clock)
            source = queue.config.incoming / "lesson.mp3"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"audio")

            queue.scan_once()
            self.assertTrue(source.exists())
            clock[0] = 59.0
            queue.scan_once()
            self.assertTrue(source.exists())
            clock[0] = 60.0
            queue.scan_once()

            self.assertFalse(source.exists())
            self.assertTrue((queue.config.output / "transcription_lesson_первые_6_минут.txt").is_file())
            self.assertTrue((queue.config.processed / "lesson.mp3").is_file())

    def test_preserves_subfolders_for_result_and_processed_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = [0.0]
            queue = self.make_queue(root, self.successful_transcribe, clock)
            source = queue.config.incoming / "course" / "day 1" / "recording.mp4"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"video")
            queue.scan_once()
            clock[0] = 60.0
            queue.scan_once()

            self.assertTrue((queue.config.output / "course" / "day 1" / "transcription_recording_первые_6_минут.txt").exists())
            self.assertTrue((queue.config.processed / "course" / "day 1" / "recording.mp4").exists())

    def test_removes_empty_incoming_subfolders_but_keeps_service_folders(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = [0.0]
            queue = self.make_queue(root, self.successful_transcribe, clock)
            source = queue.config.incoming / "course" / "day 1" / "recording.mp4"
            old_empty = queue.config.incoming / "old" / "empty"
            source.parent.mkdir(parents=True)
            old_empty.mkdir(parents=True)
            source.write_bytes(b"video")

            queue.scan_once()
            clock[0] = 60.0
            queue.scan_once()

            self.assertFalse(source.parent.exists())
            self.assertFalse(old_empty.exists())
            self.assertTrue(queue.config.incoming.is_dir())
            self.assertTrue(queue.config.working.is_dir())

    def test_second_error_moves_source_and_reason_to_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = [0.0]
            attempts = []

            def fails(source, _profile, _cancel, _progress, _test):
                attempts.append(source)
                raise RuntimeError("повреждённый файл")

            queue = self.make_queue(root, fails, clock)
            source = queue.config.incoming / "broken.wav"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"not audio")
            queue.scan_once()
            clock[0] = 60.0
            queue.scan_once()

            error_source = queue.config.errors / "broken.wav"
            self.assertEqual(len(attempts), 2)
            self.assertTrue(error_source.exists())
            self.assertIn("повреждённый файл", (queue.config.errors / "broken.wav.error.txt").read_text(encoding="utf-8"))

    def test_recovers_unfinished_file_from_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = self.make_queue(root, self.successful_transcribe, [0.0])
            unfinished = queue.config.working / "nested" / "waiting.m4a"
            unfinished.parent.mkdir(parents=True)
            unfinished.write_bytes(b"audio")

            queue.recover_working_files()

            self.assertTrue((queue.config.incoming / "nested" / "waiting.m4a").is_file())
            self.assertFalse(unfinished.exists())

    def test_unique_path_never_overwrites_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.txt"
            path.write_text("old", encoding="utf-8")
            self.assertNotEqual(unique_path(path), path)

    def test_rejects_same_folder_for_two_queue_roles(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            same = root / "one-folder"
            queue = TranscriptionQueue(QueueConfig(same, same, root / "processed", root / "errors"))
            with self.assertRaisesRegex(ValueError, "пять разных"):
                queue.validate()

    def test_cancelled_file_returns_to_incoming_instead_of_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            clock = [0.0]

            def cancelled(_source, _profile, _cancel, _progress, _test):
                raise TranscriptionCancelled()

            queue = self.make_queue(root, cancelled, clock)
            source = queue.config.incoming / "stop-me.mp3"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"audio")
            queue.scan_once()
            clock[0] = 60.0
            queue._cancel_current.set()
            queue.scan_once()

            self.assertTrue(source.exists())
            self.assertFalse((queue.config.errors / "stop-me.mp3").exists())

    def test_immediate_check_waits_for_current_transcription_to_finish(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = self.make_queue(Path(directory), self.successful_transcribe, [0.0])

            self.assertTrue(queue.trigger_now())
            self.assertTrue(queue._wake.is_set())
            queue._wake.clear()
            queue._processing.set()

            self.assertFalse(queue.trigger_now())
            self.assertFalse(queue._wake.is_set())

    def test_forced_scan_processes_an_existing_file_without_waiting_a_minute(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = self.make_queue(root, self.successful_transcribe, [0.0])
            source = queue.config.incoming / "process-now.mp3"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"audio")

            queue.scan_once(force=True)

            self.assertFalse(source.exists())
            self.assertTrue((queue.config.processed / "process-now.mp3").exists())

    def test_next_scan_starts_immediately_after_a_file_is_handled(self):
        """Интервал ожидания нужен только после пустой проверки."""
        with tempfile.TemporaryDirectory() as directory:
            queue = self.make_queue(Path(directory), self.successful_transcribe, [0.0])
            calls: list[bool] = []

            class WakeAfterEmptyScan:
                def set(self):
                    pass

                def clear(self):
                    pass

                def wait(self, _timeout):
                    queue._stop.set()

            queue.recover_working_files = lambda: None

            def scan_once(force=False):
                calls.append(force)
                return len(calls) == 1

            queue.scan_once = scan_once
            queue._wake = WakeAfterEmptyScan()

            queue._run()

            self.assertEqual(calls, [False, False])

    def test_session_file_keeps_profile_in_its_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            profiles = []

            def records_profile(source, profile, _cancel, _progress, test_mode):
                profiles.append((source, profile))
                return self.successful_transcribe(source, profile, _cancel, _progress, test_mode)

            queue = self.make_queue(root, records_profile, [0.0])
            source = queue.config.sessions_root / "client" / "session.wav"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"audio")

            queue.scan_once(force=True)

            self.assertEqual(profiles[0][1], ProcessingProfile.SESSION_2SPEAKER)
            self.assertEqual(profiles[0][0].parent, queue.config.sessions_working / "client")
            self.assertTrue((queue.config.output / "client" / "transcription_session_первые_6_минут.txt").is_file())
            self.assertTrue((queue.config.processed / "client" / "session.wav").is_file())

    def test_standard_edition_ignores_sessions_and_does_not_create_the_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            queue = TranscriptionQueue(
                QueueConfig(base / "incoming", base / "output", base / "processed", base / "errors", sessions_enabled=False),
                process=self.successful_transcribe,
            )
            self.assertFalse(queue.scan_once(force=True))
            self.assertFalse(queue.config.sessions_root.exists())

            queue.config.sessions_working.mkdir(parents=True)
            session = queue.config.sessions_working / "session.wav"
            session.write_bytes(b"session")
            standard = queue.config.incoming / "standard.wav"
            standard.write_bytes(b"audio")

            queue.recover_working_files()
            self.assertTrue(queue.scan_once(force=True))
            self.assertTrue(session.is_file())
            self.assertTrue((queue.config.processed / "standard.wav").is_file())

    def test_restart_returns_session_to_sessions(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = self.make_queue(Path(directory), self.successful_transcribe, [0.0])
            unfinished = queue.config.sessions_working / "client" / "waiting.m4a"
            unfinished.parent.mkdir(parents=True)
            unfinished.write_bytes(b"audio")

            queue.recover_working_files()

            self.assertTrue((queue.config.sessions_root / "client" / "waiting.m4a").is_file())
            self.assertFalse((queue.config.incoming / "client" / "waiting.m4a").exists())

    def test_oldest_file_wins_across_both_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            processed_profiles = []

            def records_profile(source, profile, _cancel, _progress, test_mode):
                processed_profiles.append(profile)
                return self.successful_transcribe(source, profile, _cancel, _progress, test_mode)

            queue = self.make_queue(root, records_profile, [0.0])
            standard = queue.config.incoming / "new.wav"
            session = queue.config.sessions_root / "old.wav"
            standard.parent.mkdir(parents=True)
            session.parent.mkdir(parents=True)
            standard.write_bytes(b"new")
            session.write_bytes(b"old")
            import os
            os.utime(session, (100, 100))
            os.utime(standard, (200, 200))

            queue.scan_once(force=True)

            self.assertEqual(processed_profiles, [ProcessingProfile.SESSION_2SPEAKER])

    def test_rejects_conflict_with_sessions_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            queue = TranscriptionQueue(
                QueueConfig(root / "incoming", root / "output", root / "processed", root / "errors", sessions=root / "output")
            )
            with self.assertRaisesRegex(ValueError, "пять разных"):
                queue.validate()
