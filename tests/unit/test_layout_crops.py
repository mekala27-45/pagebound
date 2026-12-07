"""Authored coordinate fixtures, not model or benchmark evidence."""
import copy
import unittest

from pagebound.extraction.layout import normalize_document
from pagebound.identity import ContractError
from test_layout import item, rendering


def frame():
    return {"width": 50, "height": 50, "raster_bounds": [60, 80, 160, 180]}


class CropLayoutTests(unittest.TestCase):
    def test_crop_offset_and_scale_for_both_origins_and_renderings(self):
        for variant in ("digital", "scan"):
            for origin, expected in (
                ("TOPLEFT", [[80, 120], [120, 120], [120, 160], [80, 160]]),
                ("BOTTOMLEFT", [[80, 100], [120, 100], [120, 140], [80, 140]]),
            ):
                with self.subTest(variant=variant, origin=origin):
                    row = normalize_document(
                        {"texts": [item(1, origin=origin)]}, rendering(4, variant),
                        converted_page_number=1, crop_frame=frame(),
                    )[0]
                    self.assertEqual(row["polygon"], expected)
                    self.assertEqual(row["page_id"], "S1-p4")
                    self.assertEqual(row["crop_frame"], frame())

    def test_nonuniform_resize_and_full_crop_boundary(self):
        doc = {"pictures": [item(2)]}
        doc["pictures"][0]["prov"][0]["bbox"].update(l=0, t=0, r=50, b=25)
        crop = {"width": 50, "height": 25, "raster_bounds": [60, 80, 160, 180]}
        row = normalize_document(doc, rendering(), crop_frame=crop)[0]
        self.assertEqual(row["polygon"], [[60, 80], [160, 80], [160, 180], [60, 180]])

    def test_converted_page_selection_does_not_leak_other_pages(self):
        doc = {"texts": [item(1, "first"), item(2, "second")]}
        rows = [normalize_document(doc, rendering(i), crop_frame=frame())[0] for i in (0, 1)]
        self.assertEqual([r["raw_text"] for r in rows], ["first", "second"])
        self.assertEqual([r["page_id"] for r in rows], ["S1-p0", "S1-p1"])
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertEqual(normalize_document({"texts": [item(1)]}, rendering(), crop_frame=frame()), [])

    def test_box_outside_crop_rejected_even_inside_full_raster(self):
        for origin in ("TOPLEFT", "BOTTOMLEFT"):
            for changes in ({"l": -1}, {"r": 51}, {"t": -1}, {"b": 51}):
                with self.subTest(origin=origin, changes=changes), self.assertRaises(ContractError):
                    doc = {"texts": [item(2, origin=origin)]}
                    doc["texts"][0]["prov"][0]["bbox"].update(changes)
                    normalize_document(doc, rendering(), crop_frame=frame())

    def test_invalid_crop_frames_fail_even_with_empty_document(self):
        bad_frames = [False, [], {}, {**frame(), "extra": 1}]
        for key in ("width", "height"):
            bad_frames.extend({**frame(), key: v} for v in (None, True, "50", 0, -1, float("nan"), float("inf")))
        bad_frames.extend({**frame(), "raster_bounds": v} for v in (
            None, {}, "6080160180", [0, 0, 1], [True, 0, 10, 10],
            [0, 0, float("inf"), 10], [-1, 0, 10, 10], [0, 0, 201, 10],
            [0, 0, 10, 221], [10, 0, 10, 10], [20, 0, 10, 10],
        ))
        for crop in bad_frames:
            with self.subTest(crop=crop), self.assertRaises(ContractError):
                normalize_document({}, rendering(), crop_frame=crop)

    def test_frame_bound_to_identity_and_inputs_unchanged(self):
        doc, render, crop = {"tables": [item(2)]}, rendering(), frame()
        before = copy.deepcopy((doc, render, crop))
        first = normalize_document(doc, render, crop_frame=crop)[0]
        other = {**crop, "raster_bounds": [50, 80, 150, 180]}
        second = normalize_document(doc, render, crop_frame=other)[0]
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual((doc, render, crop), before)
        crop["raster_bounds"][0] = 0
        self.assertEqual(first["crop_frame"]["raster_bounds"][0], 60)

    def test_full_page_contract_unchanged_when_crop_omitted(self):
        doc, render = {"texts": [item(2)]}, rendering()
        default = normalize_document(doc, render)
        self.assertEqual(default, normalize_document(doc, render, crop_frame=None))
        self.assertNotIn("crop_frame", default[0])
        self.assertEqual(default[0]["polygon"], [[20, 40], [60, 40], [60, 80], [20, 80]])


if __name__ == "__main__":
    unittest.main()
