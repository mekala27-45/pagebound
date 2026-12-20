import json
import subprocess
import unittest
from unittest.mock import Mock, patch

from evaluator.receipt_review import review_desk as desk
from evaluator.receipt_review import row_retry as retry


class RowRetry(unittest.TestCase):
    def test_never_selects_a_subset_of_competing_labels(self):
        boxes = [[0, y, 20, y+10] for y in (0, 30, 60, 90)]
        self.assertEqual(retry.schedule(["TOTAL"] * 4, boxes, 60, 100),
                         (None, "budget_exceeded", []))
        self.assertEqual(retry.schedule(["?"], boxes[:1], 60, 100), (None, "no_label", []))
        _, _, jobs = retry.schedule(["TOTAL", "TOTAL:"], boxes[::3], 60, 100)
        self.assertEqual([j["bounds"] for j in jobs], [[0, 0, 60, 15], [0, 85, 60, 100]])

    def test_keeps_readable_first_pass_without_extra_work(self):
        self.assertEqual(retry.schedule(["TOTAL", "12.34"], [[0, 1, 10, 8], [20, 1, 35, 8]], 50, 10),
                         (1234, "first_pass", []))

    def test_coordinates_bind_the_reread_to_the_original_label(self):
        line = {"stream": [["TOTAL", "12.34"], [[4, 10, 40, 30], [60, 10, 90, 30]]]}
        bounds = [0, 100, 60, 120]
        result = retry.inspect_line([2, 105, 20, 115], bounds, line)
        self.assertEqual(result["mapped"][1], [30, 105, 45, 115])
        self.assertEqual(result["cents"], 1234)
        shifted = retry.inspect_line([20, 105, 40, 115], bounds, line)
        self.assertEqual(shifted["status"], "anchor_mismatch")
        self.assertIsNone(shifted["cents"])
        with self.assertRaisesRegex(ValueError, "Invalid strip"):
            retry.inspect_line([2, 105, 20, 115], [0, 100, 44, 120], line)

    def test_one_remaining_total_requires_every_other_row_explained(self):
        boxes = [[0, 0, 12, 10], [15, 0, 25, 10], [30, 0, 40, 10]]
        quantity = retry.classify(["TOTAL", "QTY", "1"], boxes)
        self.assertEqual(quantity, ("auxiliary", None))
        price = dict(status="price", cents=1234)
        self.assertEqual(retry.decide([price, dict(status=quantity[0])]), (1234, "retry_proposal"))
        self.assertEqual(retry.decide([price, price]), (None, "competing_totals"))
        for status in ("layout", "unreadable", "timeout", "ocr_error", "anchor_mismatch"):
            self.assertEqual(retry.decide([dict(status=status), price]), (None, "incomplete_evidence"))

    def test_timeout_keeps_a_failed_observation(self):
        image = Mock()
        image.crop.return_value.size = (80, 20)
        image.crop.return_value.width, image.crop.return_value.height = 80, 20
        with patch.dict("sys.modules", {"PIL": Mock()}), patch.object(
                subprocess, "check_output", side_effect=subprocess.TimeoutExpired("ocr", 30)):
            result = retry.recognize(image, [0, 5, 80, 25], dict(engine="ocr", model="eng"))
        self.assertEqual(result["error"], "timeout")
        self.assertNotIn("stream", result)

    def test_incomplete_or_reordered_archive_fails_closed(self):
        archive = json.loads(retry.ARCHIVE.read_bytes())
        lines = next(p["lines"] for p in archive["pages"].values() if len(p["lines"]) > 1)
        lines.reverse()
        with self.assertRaisesRegex(ValueError, "order or region"):
            retry.analyze(archive)
        lines.reverse()
        lines.pop()
        with self.assertRaises(ValueError):
            retry.analyze(archive)

    def test_replay_keeps_negative_results_and_cost(self):
        expected = json.loads((retry.ARCHIVE.parent / "2026-12-19-row-results.json").read_bytes())
        result = retry.report(json.loads(retry.ARCHIVE.read_bytes()))
        self.assertEqual(expected.pop("archive_sha256"), retry.digest(retry.ARCHIVE))
        self.assertEqual(result, expected)
        self.assertEqual(result["pairs"], {"exact->exact": 2, "missing->missing": 4})
        self.assertEqual(result["extra_calls"], 8)

    def test_review_never_loads_reference_totals_for_scoring(self):
        with patch.object(retry.first, "select", side_effect=AssertionError):
            page = desk.render(desk.archived(), demo=True)
        self.assertEqual(page.count("<article hidden>"), 6)
        self.assertEqual(page.count('class="strip"'), 8)
        self.assertNotIn("reference_cents", page)
        self.assertNotIn("<img", page)
        self.assertIn("4 unresolved", page)
        self.assertNotIn("{{", page)
