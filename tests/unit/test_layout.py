import copy
import unittest

from pagebound.extraction.layout import normalize_document
from pagebound.identity import ContractError


def rendering(index=1, variant="digital"):
    return {
        "packet_id": "S1", "page_id": f"S1-p{index}",
        "physical_page_index": index, "rendering": variant,
        "sha256": "a" * 64, "source_sha256": "b" * 64,
        "canonical_height": 100, "width": 200, "height": 220,
        "transform": {"a": 2, "b": 0, "c": 0, "d": 2, "e": 0, "f": 0},
    }


def item(page, text="pressure 12 kPa", origin="TOPLEFT"):
    return {"text": text, "prov": [{"page_no": page, "bbox": {
        "l": 10, "t": 20, "r": 30, "b": 40, "coord_origin": origin,
    }}]}


class LayoutPageTests(unittest.TestCase):
    def test_full_document_never_relabels_first_page(self):
        for kind in ("texts", "tables", "pictures"):
            with self.subTest(kind=kind):
                doc = {kind: [item(1, "other page"), item(2, "target page")]}
                rows = normalize_document(doc, rendering())
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["raw_text"], "target page")
                self.assertEqual(rows[0]["page_id"], "S1-p1")

    def test_missing_target_does_not_fall_back_to_first_page(self):
        self.assertEqual(normalize_document({"texts": [item(1)]}, rendering()), [])

    def test_explicit_split_page_preserves_source_identity(self):
        doc = {"texts": [item(1), item(2, "unrelated")]}
        rows = normalize_document(doc, rendering(4), converted_page_number=1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["page_id"], "S1-p4")
        self.assertEqual(rows[0]["converted_page_number"], 1)

    def test_mapping_participates_in_identity(self):
        first = normalize_document({"texts": [item(1)]}, rendering(), converted_page_number=1)
        second = normalize_document({"texts": [item(2)]}, rendering())
        self.assertNotEqual(first[0]["id"], second[0]["id"])

    def test_invalid_explicit_page_numbers(self):
        for page in (True, False, 0, -1, 1.0, "1", [], {}):
            with self.subTest(page=page), self.assertRaises(ContractError):
                normalize_document({}, rendering(), converted_page_number=page)

    def test_invalid_source_page_index(self):
        for index in (True, -1, 1.0, "1"):
            with self.subTest(index=index), self.assertRaises(ContractError):
                normalize_document({}, rendering(index))

    def test_invalid_provenance_page_number(self):
        for page in (True, 0, -1, 1.0, "1", None):
            with self.subTest(page=page), self.assertRaises(ContractError):
                normalize_document({"texts": [item(page)]}, rendering(0))

    def test_scan_bottom_left_uses_converted_scan_height(self):
        # The expanded scan is 110 points tall; original canonical page is 100.
        doc = {"texts": [item(1, origin="BOTTOMLEFT")]}
        rows = normalize_document(doc, rendering(4, "scan"), converted_page_number=1)
        self.assertEqual(rows[0]["polygon"], [[20, 140], [60, 140], [60, 180], [20, 180]])

    def test_digital_transform_and_inputs_unchanged(self):
        doc = {"texts": [item(2, origin="BOTTOMLEFT")]}
        render = rendering()
        before = copy.deepcopy((doc, render))
        rows = normalize_document(doc, render)
        self.assertEqual(rows[0]["polygon"], [[20, 120], [60, 120], [60, 160], [20, 160]])
        self.assertEqual((doc, render), before)

    def test_first_page_still_works(self):
        self.assertEqual(len(normalize_document({"texts": [item(1)]}, rendering(0))), 1)


if __name__ == "__main__":
    unittest.main()
