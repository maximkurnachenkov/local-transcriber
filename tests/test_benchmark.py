import unittest
from src.benchmark import score


class BenchmarkTests(unittest.TestCase):
    def test_score_reports_word_errors_and_alignment(self):
        result = score("энергия гнева", "энергия неба", ["энергия", "гнев"])
        self.assertEqual(result["substitution"], 1)
        self.assertEqual(result["deletion"], 0)
        self.assertEqual(result["insertion"], 0)
        self.assertAlmostEqual(result["wer"], 0.5)
        self.assertEqual(result["alignment"], [{"operation": "substitution", "gold": "гнева", "asr": "неба"}])

