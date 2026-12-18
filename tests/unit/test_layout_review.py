import unittest

from scripts.demo_layout_review import review
from pagebound.identity import ContractError, digest
from test_layout import item, rendering


class LayoutReviewTests(unittest.TestCase):
    def test_search_cannot_return_another_pages_text(self):
        document = {"texts": [item(1, "pressure 99 kPa"), item(2, "pressure 12 kPa")]}
        report = review(document, rendering(), "pressure")
        self.assertEqual(report["status"], "evidence_found")
        self.assertEqual([r["text"] for r in report["matches"]], ["pressure 12 kPa"])
        self.assertEqual(report["extraction_digest"], digest(document))
        self.assertEqual(report["regions_indexed"], 1)
        self.assertFalse(report["fresh_model_inference"])
        self.assertEqual(report["benchmark_trials"], 0)
        self.assertEqual(report["semantic_support"], "not_evaluated")

    def test_no_match_abstains(self):
        report = review({"texts": [item(2)]}, rendering(), "voltage")
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertEqual(report["matches"], [])

    def test_out_of_raster_geometry_rejected(self):
        render = rendering()
        render["width"] = 10
        with self.assertRaisesRegex(ContractError, "outside raster"):
            review({"texts": [item(2)]}, render, "pressure")
