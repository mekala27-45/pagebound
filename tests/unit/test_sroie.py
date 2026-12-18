import unittest
from evaluator.receipt_review.sroie import cents, evaluate, predict, select


def vendor_row(name):
    return {"entities": {"company": name}}


class GeometryPilot(unittest.TestCase):
    def test_train_alias_and_supplementary_exclusion(self):
        train = {"a": vendor_row("SHOP-123 Mall")}
        test = {k: vendor_row(v) for k, v in zip("bcdef", [
            "shop 123", "Another Co", "ANOTHER outlet", "XYZ", "excluded"])}
        ids, count = select(train, test, ["f"], 1)
        self.assertEqual(count, 1)
        self.assertIn(ids[0], ("c", "d"))
        self.assertEqual(select(train, dict(reversed(test.items())), ["f"], 1)[0], ids)
        with self.assertRaises(ValueError):
            select(train, test, ["f"], 2)

    def test_exact_cents(self):
        self.assertEqual(cents("RM 1,234.05"), 123405)
        for value in ("1.234", "-5.00", "3,12.00", "7", None):
            self.assertIsNone(cents(value))

    def test_geometry_and_annotation_order_can_disagree(self):
        words = ["25.00", "TOTAL :", "30.00"]
        boxes = [[60, 5, 90, 15], [0, 0, 40, 10], [60, 30, 90, 40]]
        self.assertEqual(predict(words, boxes), ("unique_label", 3000, 2500))
        self.assertIsNone(predict(words + ["?"], boxes + [[45, 0, 55, 10]])[2])
        self.assertEqual(predict(words, boxes[:-1])[0], "invalid_geometry")
        self.assertEqual(predict(["TOTAL", "TOTAL", "30.00"], boxes)[0], "multiple_labels")

    def test_same_row_uses_half_the_shorter_box_height(self):
        words = ["TOTAL", "12.34"]
        label = [0, 0, 50, 20]
        # The price box is ten pixels tall. Five pixels of overlap qualify.
        at_limit = [label, [60, 15, 110, 25]]
        one_pixel_below = [label, [60, 16, 110, 26]]
        self.assertEqual(predict(words, at_limit), ("unique_label", 1234, 1234))
        self.assertEqual(predict(words, one_pixel_below), ("unique_label", 1234, None))

    def test_wrong_agreement_unknown_and_review_stay_in_denominator(self):
        data = {k: dict(words=[label, "3.00"], bboxes=[[1, 1, 20, 10], [30, 1, 40, 10]],
                        entities={"total": gold})
                for k, label, gold in [("a", "TOTAL", "4.00"), ("b", "TOTAL", None),
                                       ("c", "SUBTOTAL", "2.00")]}
        summary = evaluate(data, list(data))["summary"]
        self.assertEqual(summary["n"], 3)
        self.assertEqual(summary["unknown_gold"], 1)
        self.assertEqual(summary["wrong_agreements"], 1)
        self.assertEqual(summary["same_row"]["manual_review"], 1)
        self.assertEqual(sum(summary["pairs"].values()), 3)
