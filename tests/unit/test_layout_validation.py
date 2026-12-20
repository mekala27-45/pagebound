import unittest
from copy import deepcopy
from pagebound.extraction.layout import normalize_document
from pagebound.identity import ContractError
from test_layout import item, rendering


class LayoutValidationTests(unittest.TestCase):
    def test_unknown_or_missing_origin_rejected(self):
        for origin in (None, '', 'CENTER', 'NOTBOTTOMLEFT', [], {}):
            with self.subTest(origin=origin), self.assertRaises(ContractError):
                normalize_document({'texts': [item(2, origin=origin)]}, rendering())

    def test_missing_coordinate_rejected(self):
        for key in ('l', 't', 'r', 'b'):
            row = item(2)
            del row['prov'][0]['bbox'][key]
            with self.subTest(key=key), self.assertRaises(ContractError):
                normalize_document({'texts': [row]}, rendering())

    def test_non_numeric_coordinates_rejected(self):
        for value in (True, '10', None, [], {}, float('inf'), float('nan')):
            row = item(2)
            row['prov'][0]['bbox']['l'] = value
            with self.subTest(value=value), self.assertRaises(ContractError):
                normalize_document({'texts': [row]}, rendering())

    def test_degenerate_and_outside_boxes_rejected(self):
        for changes in ({'r': 10}, {'r': 5}, {'b': 20}, {'l': -1}, {'r': 101}):
            row = item(2)
            row['prov'][0]['bbox'].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ContractError):
                normalize_document({'texts': [row]}, rendering())

    def test_non_object_box_rejected(self):
        for value in (None, [], 'bbox'):
            row = item(2)
            row['prov'][0]['bbox'] = value
            with self.subTest(value=value), self.assertRaises(ContractError):
                normalize_document({'texts': [row]}, rendering())

    def test_valid_geometry_is_preserved_without_mutation(self):
        doc = {'texts': [item(2)]}
        before = deepcopy(doc)
        self.assertEqual(normalize_document(doc, rendering())[0]['polygon'],
                         [[20, 40], [60, 40], [60, 80], [20, 80]])
        self.assertEqual(doc, before)

    def test_other_page_invalid_box_does_not_poison_target(self):
        other = item(1, origin=None)
        rows = normalize_document({'texts': [other, item(2)]}, rendering())
        self.assertEqual(len(rows), 1)
