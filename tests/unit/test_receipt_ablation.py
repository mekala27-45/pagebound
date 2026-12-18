import unittest

from evaluator.receipt_review.ablation import check_split, policies, score


def box(text, x, y=0, confidence=1):
    return dict(text=text, score=confidence,
                quad=[[x, y], [x+40, y], [x+40, y+10], [x, y+10]])


class AblationTests(unittest.TestCase):
    def test_veto_checks_both_scores_and_leaves_baseline_intact(self):
        for index in (0, 1):
            for value in (0.8999, True, None, 1.01, float("nan"), "1", 0.90, 1):
                boxes = [box("TOTAL", 0), box("20.000", 60)]
                boxes[index]["score"] = value
                results = policies(boxes, 120, 60)
                self.assertEqual(results["baseline"]["total_idr"], 20000)
                expected = 20000 if type(value) in (float, int) and value in (0.9, 1) else None
                for arm in ("confidence", "full"):
                    self.assertEqual(results[arm]["total_idr"], expected)

    def test_payment_checks_only_in_full(self):
        boxes = [box("TOTAL", 0), box("20.000", 60), box("CASH", 0, 20),
                 box("50.000", 60, 20), box("CHANGE", 0, 40), box("40.000", 60, 40)]
        results = policies(boxes, 120, 60)
        self.assertEqual(results["confidence"]["total_idr"], 20000)
        self.assertEqual(results["full"]["reason"], "payment_conflict")

    def test_paired_counts_keep_unknown_and_review_distinct(self):
        cases = {"a": policies([box("TOTAL", 0), box("50", 60, confidence=0.8)], 120, 60),
                 "b": policies([box("TOTAL", 0), box("50", 60)], 120, 60),
                 "c": policies([], 120, 60)}
        refs = {key: {"gold": {"total": 60 if key == "a" else None}} for key in cases}
        report, rows = score(cases, refs)
        self.assertEqual(report["unknown_gold"], 2)
        self.assertEqual(report["arms"]["baseline"], dict(wrong=1, correct=0, unknown=1, review=1))
        self.assertEqual(report["pairs"]["baseline->confidence"]["transitions"],
                         {"wrong->review": 1, "unknown->unknown": 1, "review->review": 1})
        self.assertEqual(rows[2]["confidence"], "review")
        self.assertEqual(len(report["pairs"]), 3)

    def test_no_replacement_or_reuse(self):
        ids = list(range(100))
        data = dict.fromkeys(ids)
        check_split(ids[32:], ids[:32], data, data)
        for invalid in (ids[31:99], ids[33:], ids[32:99] + [98]):
            with self.assertRaises(ValueError):
                check_split(invalid, ids[:32], data, data)
        with self.assertRaises(ValueError):
            check_split(ids[32:], ids[:32], data, {})
