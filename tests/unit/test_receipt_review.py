import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluator.receipt_review.run import read_rows, run
from pagebound.receipt import decide, rupiah


def box(text, x, y, score=0.98):
    return dict(text=text, score=score,
                quad=[[x, y], [x + 60, y], [x + 60, y + 12], [x, y + 12]])


def payment():
    return [box("20.000", 100, 0), box("TOTAL:", 0, 0),
            box("100.000", 100, 20), box("CASH", 0, 20),
            box("80.000", 100, 40), box("CHANGE", 0, 40)]


class ReceiptTests(unittest.TestCase):
    def test_whole_rupiah(self):
        for text in ["Rp. 1.234.500", "1,234,500", "1234500"]:
            self.assertEqual(rupiah(text), 1234500)
        for text in ["-500", "1.234,500", "00", "10,00", "2O00", "1e5", "+5"]:
            self.assertIsNone(rupiah(text))

    def test_cash_tendered_is_not_the_total(self):
        boxes = payment()
        self.assertEqual(decide(boxes, 200, 60, guarded=False)["total_idr"], 100000)
        result = decide(boxes, 200, 60)
        self.assertEqual(result["total_idr"], 20000)
        self.assertEqual(result["reason"], "payment_confirmed_fallback")
        self.assertEqual(result["evidence"][0]["quad"], boxes[0]["quad"])

    def test_incomplete_or_inconsistent_payment(self):
        boxes = payment()
        self.assertEqual(decide(boxes[:4], 200, 60)["status"], "review")
        boxes[4]["text"] = "81.000"
        self.assertEqual(decide(boxes, 200, 60)["reason"], "payment_conflict")

    def test_ambiguity_and_bad_geometry_never_stage(self):
        pair = [box("Total", 0, 0), box("42.000", 100, 0)]
        self.assertEqual(decide(pair, 300, 60)["total_idr"], 42000)
        for boxes in [pair * 2, pair + [box("2", 200, 0)], [box("subtotal", 0, 0), pair[1]],
                      [pair[0], box("42000", 100, 0, 0.2)], [pair[0], box("42", 280, 0)]]:
            self.assertIsNone(decide(boxes, 300, 60)["total_idr"])

    def test_changed_cache_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "test-ocr.jsonl").write_text("{}")
            with self.assertRaisesRegex(ValueError, "Git blob"):
                read_rows(folder, "test", "ocr", False)

    def test_export_is_independent_of_labels_and_retains_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ocr = {"a": {"boxes": payment()}, "b": {"boxes": []}}
            refs = {key: dict(width=200, height=60, gold={"total": None}) for key in ocr}
            for expected in [None, 12]:
                refs["a"]["gold"]["total"] = expected
                output = folder / str(expected)
                with patch("evaluator.receipt_review.run.read_rows", side_effect=[ocr, refs]):
                    result = run(folder, "dev", output)["guarded"]
                self.assertEqual((output / "staged.csv").read_text(), "receipt_id,total_idr\na,20000\n")
                self.assertEqual(result["wrong_accepted"], int(expected is not None))
                self.assertEqual(result["unverified_accepted"], int(expected is None))
                self.assertEqual(json.loads((output / "guarded.json").read_text())[1]["status"], "review")
