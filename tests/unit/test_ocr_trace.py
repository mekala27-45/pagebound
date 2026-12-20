import unittest
from unittest.mock import patch

from evaluator.receipt_review import ocr_trace as trace


class WordTrace(unittest.TestCase):
    def test_distinguish_empty_ocr_from_missing_and_conflicting_labels(self):
        self.assertIn("No OCR words", trace.describe([], []))
        box = [0, 0, 10, 10]
        self.assertIn("No total label", trace.describe(["?"], [box]))
        conflict = trace.describe(["TOTAL", "TOTAL"], [box, [0, 20, 10, 30]])
        self.assertIn("2 total labels", conflict)
        self.assertNotIn("Next box", conflict)

    def test_masked_neighbor_is_not_skipped_to_reach_a_price(self):
        words = ["TOTAL", "?", "56.80"]
        boxes = [[0, 0, 20, 10], [24, 0, 28, 10], [30, 5, 70, 15]]
        html = trace.describe(words, boxes)
        self.assertIn("2 boxes on the right", html)
        self.assertIn("#1 masked", html)
        self.assertIn("#2 56.80", html)
        self.assertIn("Abstain", html)
        self.assertNotIn("Propose 56.80", html)

    def test_next_word_can_be_off_row_and_no_free_text_is_rendered(self):
        words = ["TOTAL", "<private>", "12.30"]
        boxes = [[0, 0, 20, 10], [24, 6, 30, 16], [40, 0, 70, 10]]
        html = trace.describe(words, boxes)
        self.assertNotIn("private", html)
        self.assertIn("Propose 12.30", html)
        self.assertIn("#1 masked", html)
        self.assertIn("#2 12.30", html)

    def test_changed_archive_is_rejected_before_rendering(self):
        with patch.object(trace, "WORDS_SHA256", "0" * 64):
            with self.assertRaisesRegex(ValueError, "archive"):
                trace.render()

    def test_offline_demo_keeps_splits_separate_without_gold(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError):
            html = trace.render()
        self.assertEqual(html.count("<details"), 12)
        self.assertEqual(html.split("Holdout")[0].count("<details"), 4)
        self.assertNotIn("entities", html)
        self.assertNotIn("<script", html)
