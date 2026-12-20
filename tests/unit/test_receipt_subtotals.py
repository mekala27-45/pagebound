import unittest

from evaluator.receipt_review.subtotals import audit, extract


def receipt(reference="20.00", coupon="5.00", change="5.00"):
    labels = ["SUB-TOTAL", "COUPON DISCOUNT", "GRAND TOTAL", "PAYMENT", "CHANGE DUE"]
    amounts = ["25.00", coupon, "20.00", "25.00", change]
    boxes = [[x, y, x + 10, y + 10] for x in (0, 20, 40) for y in range(0, 100, 20)]
    return {
        "words": labels + [":"] * 5 + amounts,
        "bboxes": boxes,
        "entities": {"total": reference},
    }


class SubtotalAudit(unittest.TestCase):
    def test_reference_does_not_select_or_rewrite_the_amount(self):
        rows = {
            str(i): receipt(ref)
            for i, ref in enumerate(("25.00", "20.00", None, "17.00"))
        }
        result = audit(rows)
        self.assertEqual(
            result["reference_matches"],
            {"subtotal": 1, "grand_total": 1, "unknown": 1, "other": 1},
        )
        for row in result["rows"]:
            self.assertEqual(
                row["fields"]["grand_total"],
                {"cents": 2000, "label_box": 2, "amount_box": 12},
            )
            self.assertEqual(row["grouped_cents"], 2000)
            self.assertTrue(row["both_match_grand_total"])

    def test_one_cent_conflict_on_either_calculation(self):
        result = audit({"a": receipt(coupon="5.01"), "b": receipt(change="4.99")})
        self.assertEqual(result["complete"], 2)
        self.assertEqual(result["both_match_grand_total"], 0)
        self.assertEqual(result["rows"][0]["after_coupon_cents"], 1999)
        self.assertEqual(result["rows"][1]["net_paid_cents"], 2001)

    def test_zero_adjustment_allows_both_labels_to_match(self):
        row = receipt(coupon="0.00")
        row["words"][10] = "20.00"
        self.assertEqual(
            audit({"a": row})["reference_matches"], {"subtotal+grand_total": 1}
        )

    def test_missing_duplicate_or_unreadable_fields_do_not_count(self):
        rows = {}
        for i, word in ((0, "MISSING"), (1, "PAYMENT"), (7, "-"), (14, "5.0")):
            rows[i] = receipt()
            rows[i]["words"][i] = word
        self.assertEqual(audit(rows)["incomplete_or_ambiguous"], 4)

    def test_two_labels_cannot_share_a_price(self):
        row = receipt()
        row["bboxes"][4] = row["bboxes"][3]
        self.assertIsNone(extract(row["words"], row["bboxes"]))
        self.assertIsNone(extract(row["words"], row["bboxes"][:-1]))
