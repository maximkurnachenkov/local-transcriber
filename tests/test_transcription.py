import hashlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

from src import transcription
from src.transcription import (
    TimedWord,
    boundary_duplicate_cleanup,
    hidden_process_options,
    hide_gigaam_ffmpeg_windows,
    reconcile_overlap,
)


def timed(words, start=18.0):
    return [TimedWord(word, start + index * 0.2, start + index * 0.2 + 0.15) for index, word in enumerate(words)]


class TranscriptionTests(unittest.TestCase):
    def test_download_without_console_retries_and_replaces_corrupt_cache(self) -> None:
        payload = b"complete checkpoint"
        expected_hash = hashlib.sha256(payload).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v3_rnnt.ckpt"
            path.write_bytes(b"old partial checkpoint")
            with (
                patch.object(transcription, "gigaam_model_path", return_value=path),
                patch.object(transcription, "GIGAAM_MODEL_SHA256", expected_hash),
                patch("sys.stdout", None),
                patch("sys.stderr", None),
                patch.object(transcription, "urlopen") as request,
            ):
                cut_response = io.BytesIO(b"interrupted")
                cut_response.headers = {"Content-Length": str(len(payload))}
                complete_response = io.BytesIO(payload)
                complete_response.headers = cut_response.headers
                request.side_effect = [cut_response, complete_response]

                def ignore_progress(_message, _fraction):
                    pass

                with self.assertRaisesRegex(RuntimeError, "попробуйте снова"):
                    transcription.prepare_gigaam_model(lambda: False, ignore_progress)
                self.assertEqual(path.read_bytes(), b"old partial checkpoint")
                self.assertEqual(list(path.parent.glob("*.part")), [])
                self.assertEqual(transcription.prepare_gigaam_model(lambda: False, ignore_progress), path)
                self.assertEqual(path.read_bytes(), payload)
                self.assertEqual(transcription.prepare_gigaam_model(lambda: False, ignore_progress), path)
                self.assertEqual(request.call_count, 2)

    def test_installed_media_tool_does_not_need_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            bundled = home / "ffmpeg" / "ffprobe.exe"
            bundled.parent.mkdir()
            bundled.touch()
            with (
                patch("sys.frozen", True, create=True),
                patch("sys.executable", str(home / "LocalTranscriber.exe")),
                patch.object(transcription.shutil, "which", return_value=None) as lookup,
            ):
                self.assertEqual(transcription.find_media_tool("ffprobe"), str(bundled))
                lookup.assert_not_called()

    def test_media_commands_are_hidden_on_windows(self) -> None:
        options = hidden_process_options()
        if os.name == "nt":
            self.assertEqual(options, {"creationflags": subprocess.CREATE_NO_WINDOW})
        else:
            self.assertEqual(options, {})

    def test_gigaam_ffmpeg_command_is_hidden_on_windows(self) -> None:
        calls = []
        module = ModuleType("test_gigaam_preprocess")

        def original_run(*args, **kwargs):
            calls.append((args, kwargs))
            return "done"

        module.run = original_run
        hide_gigaam_ffmpeg_windows(module)
        result = module.run(["ffmpeg"], check=True)

        self.assertEqual(result, "done")
        if os.name == "nt":
            self.assertEqual(calls[0][1]["creationflags"], subprocess.CREATE_NO_WINDOW)
            self.assertTrue(module._local_transcriber_hidden_run)
        else:
            self.assertNotIn("creationflags", calls[0][1])

    def test_exact_duplicate_is_kept_once(self) -> None:
        previous = timed("мы переходим в храмовое пространство".split())
        current = timed("мы переходим в храмовое пространство".split()) + timed(["дальше"], 21.0)
        merged, diagnostic = reconcile_overlap(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in merged], "мы переходим в храмовое пространство дальше".split())
        self.assertEqual(diagnostic["decision"], "merged_high_confidence")

    def test_partial_duplicate_keeps_word_present_only_in_previous(self) -> None:
        previous = timed("вы всегда можете регулировать глубину".split())
        current = timed("можете регулировать".split(), 18.4) + timed(["дальше"], 21.0)
        merged, diagnostic = reconcile_overlap(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in merged], "вы всегда можете регулировать глубину дальше".split())
        self.assertIn("глубину", diagnostic["kept_only_previous"])

    def test_fuzzy_duplicate_adds_only_new_tail(self) -> None:
        previous = timed("а у тебя ну я не знаю как то".split())
        current = timed("а у тебя ну я не знаю как это".split()) + timed("ну короче".split(), 21.0)
        merged, _diagnostic = reconcile_overlap(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in merged], "а у тебя ну я не знаю как то ну короче".split())

    def test_equal_phrase_outside_overlap_is_not_removed(self) -> None:
        previous = timed("да да да".split(), 10.0)
        current = timed("да да да".split(), 25.0)
        merged, diagnostic = reconcile_overlap(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in merged], "да да да да да да".split())
        self.assertEqual(diagnostic["removed_tokens"], 0)

    def test_boundary_cleanup_removes_exact_same_time_duplicate(self) -> None:
        previous = timed("глубокий вдох".split(), 18.0)
        current = timed("вдох и выдыхаете".split(), 18.2)
        kept, removals = boundary_duplicate_cleanup(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in kept], ["и", "выдыхаете"])
        self.assertEqual([item["token"] for item in removals], ["вдох"])

    def test_boundary_cleanup_keeps_real_repetition_with_different_time(self) -> None:
        previous = [TimedWord("да", 18.0, 18.1)]
        current = [TimedWord("да", 18.8, 18.9)]
        kept, removals = boundary_duplicate_cleanup(previous, current, 18.0, 20.0)
        self.assertEqual(kept, current)
        self.assertEqual(removals, [])

    def test_reconcile_removes_single_duplicate_only_at_same_time(self) -> None:
        previous = [TimedWord("вдох", 18.0, 18.2)]
        current = [TimedWord("вдох", 18.05, 18.25), TimedWord("дальше", 21.0, 21.2)]
        merged, diagnostic = reconcile_overlap(previous, current, 18.0, 20.0)
        self.assertEqual([word.text for word in merged], ["вдох", "дальше"])
        self.assertEqual(diagnostic["decision"], "single_exact_boundary_duplicate_removed")
