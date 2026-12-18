import unittest

from evaluator.receipt_review import sroie
from evaluator.receipt_review.word_groups import compare, grouped_amount, split_words


def line(*words):
    return list(words), [[20*i, 0, 20*i+18, 10] for i in range(len(words))]


class GroupedTotals(unittest.TestCase):
    def test_reconstructs_label_and_currency_in_spatial_order(self):
        words, boxes = line("Total", "Payable", ":", "RM", "1,234.05")
        self.assertIsNone(sroie.predict(words, boxes)[2])
        self.assertEqual(grouped_amount(words[::-1], boxes[::-1]), 123405)

    def test_rejects_subtotal_and_unexplained_tokens(self):
        self.assertEqual(sroie.predict(*line("SUB", "TOTAL", "19.00"))[2], 1900)
        for tokens in [("SUB", "TOTAL", "19.00"), ("TOTAL", "TAX", "19.00"),
                       ("TOTAL", "19.00", "20.00"), ("TOTAL", "TOTAL", "19.00"),
                       ("TOTAL", "-", "19.00"), ("TOTAL", "RM", "12.3")]:
            with self.subTest(tokens=tokens):
                self.assertIsNone(grouped_amount(*line(*tokens)))

    def test_half_overlap_qualifies_but_crossing_boxes_do_not(self):
        words, boxes = line("TOTAL", "12.00")
        boxes[1] = [18, 5, 40, 15]
        self.assertEqual(grouped_amount(words, boxes), 1200)
        for box in ([18, 6, 40, 16], [17, 0, 40, 10], [40, 0, 40, 10]):
            self.assertIsNone(grouped_amount(words, [boxes[0], box]))
        self.assertIsNone(grouped_amount(words, boxes[:1]))

    def test_simulation_preserves_outer_edges_and_narrow_boxes(self):
        words, boxes = split_words(["GRAND TOTAL", "RM 1.00"], [[1, 0, 12, 9], [15, 0, 16, 9]])
        self.assertEqual(words, ["GRAND", "TOTAL", "RM 1.00"])
        self.assertEqual(boxes, [[1, 0, 6, 9], [6, 0, 12, 9], [15, 0, 16, 9]])
        self.assertEqual(grouped_amount(words, boxes), 100)

    def test_same_candidate_can_be_wrong_or_unscorable(self):
        words, boxes = line("GRAND TOTAL", ":", "33.00")
        rows = [{"words": words, "bboxes": boxes, "entities": {"total": ref}}
                for ref in ("60.60", None, "33.00")]
        for simulate in (False, True):
            report = compare(rows, simulate=simulate)
            self.assertEqual(report["pairs"], {"missing->wrong": 1, "missing->unknown": 1,
                                               "missing->exact": 1})
            self.assertEqual(report["unknown_gold"], 1)
