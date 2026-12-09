"""Authored TSV contracts; these are not model execution evidence."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.probe_crop_ocr import map_words
from pagebound.identity import ContractError

HEADER = 'level\tleft\ttop\twidth\theight\tconf\ttext\n'
FRAME = {'width': 50, 'height': 40, 'raster_bounds': [60,80,110,120]}

class CropOCRTests(unittest.TestCase):
    def test_maps_crop_pixel_words_to_page(self):
        word = map_words(HEADER+'5\t1\t2\t10\t12\t95.5\tpressure\n', FRAME)[0]
        self.assertEqual(word['polygon'], [[61,82],[71,82],[71,94],[61,94]])
        self.assertEqual(word['text'], 'pressure')

    def test_empty_and_nonword_rows_remain_empty(self):
        self.assertEqual(map_words(HEADER, FRAME), [])
        self.assertEqual(map_words(HEADER+'1\t0\t0\t50\t40\t-1\t\n', FRAME), [])

    def test_malformed_word_coordinates_confidence_and_extent(self):
        for row in ('5\t-1\t2\t10\t12\t95\tx', '5\t49\t2\t10\t12\t95\tx',
                    '5\t1\t2\t0\t12\t95\tx', '5\tx\t2\t10\t12\t95\tx',
                    '5\t1\t2\t10\t12\tnan\tx', '5\t1\t2\t10\t12\t101\tx'):
            with self.subTest(row=row), self.assertRaises(ContractError):
                map_words(HEADER+row+'\n', FRAME)

    def test_unknown_schema_and_mismatched_frame_rejected(self):
        with self.assertRaises(ContractError): map_words('text\nhello\n', FRAME)
        with self.assertRaises(ContractError): map_words(HEADER, {**FRAME, 'width': 51})
