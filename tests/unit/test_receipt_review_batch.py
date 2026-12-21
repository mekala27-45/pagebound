import unittest

from evaluator.receipt_review.review_batch import covers, outcome, simulated_choice, summarize


class ReceiptReviewBatchTests(unittest.TestCase):
    def test_complete_reference_requires_label_context_and_amount(self):
        required = [(10, 20, 80, 30), (10, 60, 100, 70)]
        self.assertFalse(covers(required, [(0, 0, 200, 40)]))
        self.assertFalse(covers(required, [(0, 0, 200, 69)]))
        self.assertTrue(covers(required, [(0, 0, 200, 40), (0, 40, 200, 100)]))
        self.assertFalse(covers([], [(0, 0, 200, 100)]))

    def test_crop_oracle_never_accepts_when_evidence_or_reference_missing(self):
        self.assertEqual(simulated_choice(1600, 1400, False), ("reject", None))
        self.assertEqual(simulated_choice(None, 1400, True), ("reject", None))
        self.assertEqual(simulated_choice(1600, 1400, True), ("correct", 1600))
        self.assertEqual(simulated_choice(1600, None, True), ("correct", 1600))
        self.assertEqual(simulated_choice(1600, 1600, True), ("approve", None))

    def test_unknown_reference_is_neither_right_nor_wrong(self):
        self.assertEqual(outcome(100, None), "unknown_proposed")
        self.assertEqual(outcome(None, None), "unknown_abstained")
        self.assertEqual(outcome(None, 100), "missing")

    def test_paired_transitions_include_every_case(self):
        rows = [
            dict(reference_cents=100, full_image_oracle=100, queue_proposal=90,
                 crop_oracle_export=None, reference_visible=False, action="reject"),
            dict(reference_cents=200, full_image_oracle=200, queue_proposal=None,
                 crop_oracle_export=200, reference_visible=True, action="correct"),
            dict(reference_cents=None, full_image_oracle=None, queue_proposal=300,
                 crop_oracle_export=None, reference_visible=False, action="reject"),
        ]
        report = summarize(rows)
        self.assertEqual(report["known_reference"], 2)
        self.assertEqual(report["queue_unresolved"], 1)
        self.assertEqual(report["complete_reference_in_crops"], 1)
        self.assertEqual(report["paired_transitions"], {
            "wrong -> missing": 1, "missing -> exact": 1,
            "unknown_proposed -> unknown_abstained": 1,
        })
        self.assertEqual(sum(report["scripted_review_actions"].values()), len(rows))


if __name__ == "__main__":
    unittest.main()
