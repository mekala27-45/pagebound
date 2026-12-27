from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from evaluator.receipt_review import trial, trial_report


class TrialReportTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(token=str(i), image="image", crops=[], reference=ref, proposal=proposal)
            for i, (ref, proposal) in enumerate([
                (100, None), (200, None), (None, None), (None, None),
                (400, 500), (500, 500), (600, None),
            ])
        ]

    def exports(self, totals):
        for arm in ("A", "B"):
            cards = trial.packet(self.rows, arm)["cards"]
            answers = [
                dict(token=card["token"], elapsed_ms=10,
                     cents=total if trial.assisted(arm, i) else None)
                for i, (card, total) in enumerate(zip(cards, totals, strict=True))
            ]
            yield dict(arm=arm, answers=answers)

    def test_unverified_entries_are_neither_successes_nor_errors(self):
        responses = list(self.exports([100, 99, 500, None, 400, 700, None]))
        report = trial_report.summarize(self.rows, reversed(responses))
        self.assertEqual(report["fills"], {"exact": 1, "wrong": 1, "unknown": 1})
        self.assertEqual(sum(report["fills"].values()), report["assisted"]["filled_missing"])
        self.assertEqual(report["assisted"]["corrected_to_reference"], 1)
        self.assertEqual(report["assisted"]["replaced_correct"], 1)
        self.assertEqual(report["image_to_assisted"]["missing -> exact"], 2)
        self.assertEqual(report["rows"][2]["outcomes"]["assisted"], "unknown_proposed")
        self.assertFalse(report["rows"][3]["fill"])
        self.assertNotIn("median_visible_ms", report["assisted"])
        self.assertNotIn("image_only_ms", report["rows"][0])

    def test_no_entries_and_opt_in_timing(self):
        report = trial_report.summarize(self.rows, self.exports([None] * 7), operator=True)
        self.assertEqual(report["fills"], {"exact": 0, "wrong": 0, "unknown": 0})
        self.assertEqual(report["assisted"]["median_visible_ms"], 10)
        self.assertEqual(report["assisted"]["rejected_known"], 5)
        self.assertEqual(report["assisted"]["rejected_unknown"], 2)

    def test_changed_receipt_rejects_both_exports(self):
        responses = list(self.exports([None] * 7))
        self.rows[0]["token"] = "different"
        with self.assertRaisesRegex(ValueError, "ordered evidence"):
            trial_report.summarize(self.rows, responses)

    def test_example_cannot_be_reported_as_operator_data(self):
        args = ["trial_report", "trial", "report.html", "--example", "--operator"]
        with patch("sys.argv", args), redirect_stderr(StringIO()) as err:
            with self.assertRaises(SystemExit):
                trial_report.main()
        self.assertIn("Scripted entries", err.getvalue())

    def test_existing_file_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "A.json"
            report.write_text("original", encoding="utf-8")
            rows = [dict(self.rows[0], token=str(i)) for i in range(12)]
            with patch("sys.argv", ["trial_report", folder, str(report), "--example"]), \
                    patch.object(trial, "retained", return_value=rows):
                with self.assertRaises(FileExistsError):
                    trial_report.main()
            self.assertEqual(report.read_text(encoding="utf-8"), "original")


if __name__ == "__main__":
    unittest.main()
