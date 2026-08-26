import os
import subprocess
import unittest
from types import ModuleType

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
