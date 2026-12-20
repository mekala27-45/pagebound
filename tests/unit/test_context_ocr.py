import json
from pathlib import Path
import tempfile
import unittest

from evaluator.receipt_review import context_ocr as ocr


class ContextOCR(unittest.TestCase):
    def test_mask_preserves_quantity_and_tax_context_without_copying_identifiers(self):
        words = "Store 987654321 TOTAL QUANTITY 27 TAX TOTAL: 1.44 TOTAL RM28.90".split()
        boxes = [[i * 20, y, i * 20 + 15, y + 10]
                 for y, count in [(0, 2), (20, 3), (40, 3), (60, 2)] for i in range(count)]
        masked = ocr.project(words, boxes)
        self.assertEqual(masked, "? 1 TOTAL QUANTITY 1 TAX TOTAL: 1.44 TOTAL 28.90".split())
        self.assertIsNone(ocr.grouped_amount(masked, boxes))
        self.assertEqual(ocr.total_context.proposal(masked, boxes), 2890)

    def test_mask_cannot_repair_a_duplicate_currency_marker(self):
        boxes = [[0, 0, 15, 10], [20, 0, 35, 10], [40, 0, 75, 10]]
        with self.assertRaisesRegex(ValueError, "Masking changed"):
            ocr.project(["TOTAL", "RM", "RM1.25"], boxes)

    def test_malformed_quantity_cannot_become_a_count(self):
        words = ["TOTAL", "QTY", "3?", "TOTAL", "18.00"]
        boxes = [[0, 0, 15, 10], [20, 0, 35, 10], [40, 0, 55, 10],
                 [0, 20, 15, 30], [20, 20, 35, 30]]
        self.assertIsNone(ocr.total_context.proposal(ocr.project(words, boxes), boxes))

    def test_replay_counts_wrong_and_unknown_separately(self):
        record = {"stream": [["TOTAL", "1.25"], [[0, 0, 10, 10], [15, 0, 25, 10]]]}
        data = {"plan_sha256": ocr.digest(ocr.PLAN), "records": {"a": record, "b": record}}
        result = ocr.replay(data, {"a": 123, "b": None})["selected_training"]
        self.assertEqual(result["pairs"], {"wrong->wrong": 1, "unknown->unknown": 1})
        self.assertEqual(result["unknown_gold"], 1)
        with self.assertRaisesRegex(ValueError, "Unexpected OCR artifact"):
            ocr.replay(data, {"a": 123})

    def test_rejects_changed_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "words.json"
            path.write_bytes(ocr.STREAMS.read_bytes().replace(b"28.90", b"28.80"))
            with self.assertRaisesRegex(ValueError, "Archived OCR changed"):
                ocr.load_report(path)

    def test_training_replay_matches_all_six_archived_results(self):
        report = ocr.load_report(ocr.STREAMS)
        self.assertEqual(report, json.loads((ocr.FOLDER / "2026-12-19-context-ocr.json").read_bytes()))
        self.assertEqual(report["selected_training"]["pairs"],
                         {"missing->exact": 1, "exact->exact": 1, "missing->missing": 4})
