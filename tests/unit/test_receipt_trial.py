from pathlib import Path
import unittest
from unittest.mock import patch

from evaluator.receipt_review import trial
from pagebound.identity import digest


def export(rows, arm, totals, step):
    cards = trial.packet(rows, arm)["cards"]
    return dict(arm=arm, answers=[
        dict(token=card["token"], cents=cents, elapsed_ms=i * step)
        for i, (card, cents) in enumerate(zip(cards, totals, strict=True), 1)
    ])


class ReceiptTrialTests(unittest.TestCase):
    def setUp(self):
        cases = [(100, 90), (200, 200), (300, None), (400, 400), (None, 500), (None, 600)]
        self.rows = [
            dict(token=digest(i), image=f"image-{i}", crops=[f"crop-{i}"],
                 reference=reference, proposal=proposal)
            for i, (reference, proposal) in enumerate(cases)
        ]
        self.a = export(self.rows, "A", [80, 210, None, None, 500, 600], 1)
        self.b = export(self.rows, "B", [100, 200, 300, 410, None, None], 10)

    def test_packets_hide_references_and_alternate_assistance_on_same_images(self):
        for arm, assisted_indices in [("A", {1, 3, 5}), ("B", {0, 2, 4})]:
            expected = []
            for i, row in enumerate(self.rows):
                card = dict(token=digest([row["token"], arm]), image=row["image"])
                if i in assisted_indices:
                    card.update(proposal=row["proposal"], crops=row["crops"])
                expected.append(card)
            self.assertEqual(trial.packet(self.rows, arm), dict(arm=arm, cards=expected))

    def test_requires_both_arms_once_and_rejects_relabeling(self):
        for responses in ([self.a], [self.a, self.b, self.a], [self.a, dict(self.a, arm="B")]):
            with self.assertRaises(ValueError):
                trial.score(self.rows, responses)

    def test_requires_each_answer_once_in_evidence_order(self):
        answers = self.a["answers"]
        for invalid in (answers[:-1], answers[::-1], [answers[1], *answers[1:]]):
            with self.assertRaises(ValueError):
                trial.score(self.rows, [dict(self.a, answers=invalid), self.b])
        del answers[0]["cents"]
        with self.assertRaises(ValueError):
            trial.score(self.rows, [self.a, self.b])

    @patch.object(trial, "plan", return_value=dict(cases=[dict(id="one", reference_cents=100)]))
    @patch.object(trial, "file_digest", return_value=digest("template"))
    @patch.object(trial.local_audit, "verify")
    def test_changed_evidence_invalidates_prior_exports(self, verify, _template, _plan):
        evidence = dict(source_sha256=digest("source"), proposal_cents=90)
        verify.return_value = digest("original"), evidence
        row = trial.retained(Path("trial"))[0]
        pictures = [dict(row, image="source", crops=["crop"])]
        responses = [export(pictures, arm, [100], 1) for arm in ("A", "B")]
        verify.return_value = digest("updated"), evidence
        with self.assertRaises(ValueError):
            trial.score(trial.retained(Path("trial")), responses)

    def test_rejects_invalid_amounts_and_elapsed_times_even_in_scripted_mode(self):
        invalid = dict(cents=[True, 0, -1, 1.5, "100", 10**12],
                       elapsed_ms=[False, -1, 1.5, "1", None])
        first, *rest = self.a["answers"]
        for field, values in invalid.items():
            for value in values:
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    answers = [{**first, field: value}, *rest]
                    trial.score(self.rows, [dict(self.a, answers=answers), self.b])

    def test_paired_outcomes_and_replacements_are_distinct_from_queue_results(self):
        report = trial.score(self.rows, [self.b, self.a])
        self.assertEqual(report["queue_proposals"], dict(
            exact=2, wrong=1, missing=1, unknown_proposed=2))
        self.assertEqual(report["image_only"], dict(
            reviewed=6, exact=1, wrong=2, rejected_known=1, rejected_unknown=1, entered_unknown=1))
        self.assertEqual(report["assisted"], dict(
            reviewed=6, exact=2, wrong=1, rejected_known=1, rejected_unknown=1, entered_unknown=1,
            replaced=2, corrected_to_reference=1, replaced_correct=1, filled_missing=1))
        self.assertEqual(report["image_to_assisted"], {
            "wrong -> exact": 1, "exact -> wrong": 1, "missing -> exact": 1, "wrong -> missing": 1,
            "unknown_proposed -> unknown_abstained": 1, "unknown_abstained -> unknown_proposed": 1,
        })

    def test_only_operator_mode_reports_times_by_view(self):
        scripted = trial.score(self.rows, [self.a, self.b])
        self.assertEqual(scripted["execution_mode"], "scripted_check")
        for view in ("image_only", "assisted"):
            self.assertNotIn("median_visible_ms", scripted[view])
            for row in scripted["rows"]:
                self.assertNotIn(view + "_ms", row)
        operator = trial.score(self.rows, [self.a, self.b], operator=True)
        self.assertEqual(operator["execution_mode"], "operator_reported")
        self.assertEqual(operator["image_only"]["median_visible_ms"], 12.5)
        self.assertEqual(operator["assisted"]["median_visible_ms"], 8)


if __name__ == "__main__":
    unittest.main()
