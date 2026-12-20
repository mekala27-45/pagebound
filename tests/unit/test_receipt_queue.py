import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluator.receipt_review.queue import candidate, render, review, run, summarize


def box(text, x, y, score=0.99):
    return dict(text=text, score=score,
                quad=[[x, y], [x+40, y], [x+40, y+10], [x, y+10]])


class ReviewQueueTests(unittest.TestCase):
    def test_order_disagreement_retains_both_boxes(self):
        ticket = review([box("25.000", 60, 0), box("TOTAL", 0, 0),
                         box("30.000", 60, 20)], 120, 60)
        self.assertEqual(ticket["reason"], "reading_order_conflict")
        self.assertEqual(candidate(ticket, "next"), 30000)
        self.assertEqual(candidate(ticket, "right"), 25000)
        self.assertEqual(ticket["right"][0]["index"], 0)
        self.assertEqual(ticket["next"]["index"], 2)
        self.assertNotIn("total_idr", ticket)
        result = summarize({"a": ticket}, {"a": {"gold": {"total": 25000}}})
        self.assertEqual(result["order_comparison"], {"different_amounts": 1})
        self.assertEqual(result["reasons"]["reading_order_conflict"],
                         {"reviews": 1, "next_wrong": 1, "right_exact": 1})

    def test_repeated_amounts_still_ambiguous(self):
        ticket = review([box("TOTAL", 0, 0), box("200", 60, 0),
                         box("200", 120, 0)], 180, 60)
        self.assertEqual(len(ticket["right"]), 2)
        self.assertIsNone(candidate(ticket, "right"))

    def test_zero_payment_is_evidence_only(self):
        ticket = review([box("TOTAL", 0, 0), box("300", 60, 0),
                         box("CASH", 0, 20), box("0", 60, 20),
                         box("CHANGE", 0, 40), box("0", 60, 40)], 120, 60)
        self.assertTrue(ticket["zero_pair"])
        self.assertEqual(ticket["reason"], "payment_conflict")
        self.assertIn("Cash 0", render({"a": ticket}))

    def test_exclude_accepts_and_keep_unknown_references(self):
        boxes = [box("TOTAL", 0, 0), box("300", 60, 0)]
        self.assertIsNone(review(boxes, 120, 60))
        boxes[1]["score"] = 0.89
        ticket = review(boxes, 120, 60)
        result = summarize({"a": ticket}, {"a": {"gold": {"total": None}}})
        self.assertEqual(result["reasons"]["low_confidence"], {"reviews": 1, "unknown": 1})

    def test_dev_only_no_raw_text_gold_or_overwrite(self):
        ocr = {"<id>": {"boxes": [box("total", 0, 0), box("private", 60, 0)]}}
        refs = {"<id>": {"width": 120, "height": 60, "gold": {"total": 864214}}}
        with tempfile.TemporaryDirectory() as root, patch(
                "evaluator.receipt_review.queue.read_rows", side_effect=[ocr, refs, ocr, refs]) as read:
            output = Path(root) / "review"
            run(Path(root), output)
            self.assertEqual([c.args[1:3] for c in read.call_args_list],
                             [("dev", "ocr"), ("dev", "gold")])
            html = (output / "index.html").read_text()
            self.assertIn("&lt;id&gt;", html)
            self.assertNotIn("<id>", html)
            self.assertEqual(set(json.loads((output / "queue.json").read_text())), {"<id>"})
            for path in output.iterdir():
                self.assertNotIn("private", path.read_text())
                self.assertNotIn("864214", path.read_text())
            self.assertFalse((output / "staged.csv").exists())
            with self.assertRaises(FileExistsError):
                run(Path(root), output)
