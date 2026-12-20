import unittest

from evaluator.receipt_review.total_context import compare, proposal
from evaluator.receipt_review.word_groups import grouped_amount


def receipt(*rows):
    words, boxes = [], []
    for i, row in enumerate(rows):
        for j, word in enumerate(row.split()):
            words.append(word)
            boxes.append([20*j, 20*i, 20*j+18, 20*i+10])
    return words, boxes


class TotalContext(unittest.TestCase):
    def test_auxiliary_totals_are_not_competing_prices(self):
        words, boxes = receipt("TOTAL GST : RM 1.00", "TOTAL QTY 3",
                               "SUB TOTAL 18.00", "TOTAL PAYABLE : RM 19.00")
        self.assertIsNone(grouped_amount(words, boxes))
        self.assertEqual(proposal(words, boxes), 1900)
        self.assertEqual(proposal(words[::-1], boxes[::-1]), 1900)

    def test_malformed_or_competing_rows_still_block_the_proposal(self):
        for other in ("TOTAL 19.00", "TOTAL 20.00", "TOTAL TAX 1.00",
                      "TOTAL GST", "TOTAL GST 1.00 2.00", "TOTAL QTY 1.00",
                      "TOTAL QTY RM 5", "TOTAL GST RM RM1.00", "TOTAL GST 2", "TOTAL QTY ?", "TOTAL DUE 19.00"):
            with self.subTest(other=other):
                self.assertIsNone(proposal(*receipt(other, "GRAND TOTAL 19.00")))
        self.assertIsNone(proposal(*receipt("TOTAL QTY 2", "TAX TOTAL 0.50")))

    def test_auxiliary_row_may_have_zero_tax_but_never_sets_the_total(self):
        self.assertEqual(proposal(*receipt("TAX TOTAL 0.00", "TOTAL 8.00")), 800)
        self.assertIsNone(proposal(*receipt("TAX TOTAL 1.00", "TOTAL 0.00")))

    def test_bad_geometry_never_removes_a_competing_label(self):
        words, boxes = receipt("TOTAL QTY 2", "TOTAL 19.00")
        boxes[1][0] = 17
        self.assertIsNone(proposal(words, boxes))
        self.assertIsNone(proposal(words, boxes[:-1]))

    def test_outcomes_preserve_wrong_and_unscorable_proposals(self):
        words, boxes = receipt("TOTAL QUANTITY 3", "TOTAL 19.00")
        rows = {k: dict(words=words, bboxes=boxes, entities={"total": gold})
                for k, gold in (("a", "19.00"), ("b", "18.00"), ("c", None))}
        result = compare(rows, simulate=False)
        self.assertEqual(result["pairs"], {"missing->exact": 1, "missing->wrong": 1,
                                           "missing->unknown": 1})
        self.assertEqual(result["unknown_gold"], 1)
        self.assertEqual(result["changed"]["b"]["proposal_cents"], 1900)
