import unittest

from evaluator.receipt_review.sroie_ocr import compare, project, verify_ids


class WordReplay(unittest.TestCase):
    def test_projection_keeps_intervening_boxes_without_retaining_free_text(self):
        tsv = ("level\tleft\ttop\twidth\theight\ttext\n"
               "4\t0\t0\t80\t20\t\n"
               "5\t0\t0\t25\t10\tTotal:\n"
               "5\t0\t12\t10\t8\tother\n"
               "5\t40\t0\t40\t10\t1,234.50\n")
        stream = project(tsv)
        self.assertEqual(stream[0], ["TOTAL", "?", "1234.50"])
        data = {"a": dict(words=stream[0], bboxes=stream[1], entities={"total": "1234.50"})}
        result = compare(data, ["a"], {"a": {"stream": stream}})
        self.assertEqual(result["summary"]["pairs"], {"missing->exact": 1})
        self.assertEqual(result["rows"][0]["stops"], {"next_box": "amount_parse"})

    def test_ambiguous_layout_and_wrong_value_stay_separate_from_unknown_gold(self):
        stream = [["TOTAL", "1.00", "2.00"], [[0, 0, 8, 5], [9, 0, 12, 5], [13, 0, 16, 5]]]
        data = {k: dict(words=stream[0], bboxes=stream[1], entities={"total": gold})
                for k, gold in (("a", "2.00"), ("b", ""))}
        result = compare(data, list(data), {k: {"stream": stream} for k in data})
        summary = result["summary"]
        self.assertEqual(summary["pairs"], {"wrong->missing": 1, "unknown->missing": 1})
        self.assertEqual(summary["unknown_gold"], 1)
        self.assertEqual(summary["stops"]["same_row"], {"layout": 2})

    def test_split_rejects_substituting_a_diagnostic_for_a_holdout(self):
        import hashlib

        test = {str(i): {"entities": {"company": f"{i:06d}"}} for i in range(40)}
        ids = sorted(test, key=lambda k: hashlib.sha256(k.encode()).digest())
        base = {"supplementary": [], "ids": ids[:32]}
        plan = {"diagnostic": ids[:4], "holdout": ids[32:]}
        self.assertEqual(verify_ids(plan, base, {}, test), ids[:4] + ids[32:])
        plan["holdout"][0] = ids[0]
        with self.assertRaises(ValueError):
            verify_ids(plan, base, {}, test)
