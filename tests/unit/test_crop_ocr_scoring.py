import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from evaluator.crop_ocr import evaluate, score_text, summarize


class CropScoringTests(unittest.TestCase):
    def test_empty_prediction_counts_every_missing_word(self):
        self.assertEqual(score_text('a b c', '')['word_edits'], 3)
        self.assertEqual(score_text('a b c', '')['word_error_rate'], 1)

    def test_substitution_deletion_insertion_and_excess(self):
        for expected, actual, edits in [('a b','a x',1),('a b','b',1),('a','a b',1),('a','x y z',3)]:
            with self.subTest(actual=actual):
                self.assertEqual(score_text(expected,actual)['word_edits'], edits)
        self.assertEqual(score_text('a','x y z')['word_error_rate'],3)

    def test_preserves_sign_case_order_and_punctuation(self):
        for left,right in [('-12','12'),('kPa','kpa'),('a b','b a'),('1.2','12')]:
            self.assertFalse(score_text(left,right)['exact_match'])
        self.assertTrue(score_text('café  test','cafe\u0301\ntest')['exact_match'])

    def test_micro_average_and_empty_reference(self):
        rows=[score_text('a b c',''),score_text('d','d')]
        self.assertEqual(summarize(rows)['micro_word_error_rate'],.75)
        with self.assertRaises(ValueError): score_text('','anything')
        with self.assertRaises(ValueError): summarize([])

    def test_frozen_cases_and_repeatability(self):
        result=evaluate()
        self.assertEqual(result,evaluate())
        self.assertEqual(result['summary']['word_edits'],7)
        self.assertEqual(result['summary']['reference_words'],9)
        self.assertEqual(result['summary']['exact_match_cases'],1)

    def test_changed_or_missing_evidence_refuses_scoring(self):
        for filename in ('ocr.tsv','receipt.json'):
            with self.subTest(filename=filename), tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                shutil.copytree(ROOT/'artifacts/crop-ocr', root/'artifacts/crop-ocr')
                (root/'evaluator').mkdir();(root/'scripts').mkdir()
                shutil.copy(ROOT/'evaluator/crop_ocr_reference.json',root/'evaluator')
                shutil.copy(ROOT/'scripts/probe_environment.py',root/'scripts')
                target=root/'artifacts/crop-ocr/2026-12-09/table'/filename
                target.write_bytes(target.read_bytes()+b' ')
                with self.assertRaises(ValueError):evaluate(root)
                target.unlink()
                with self.assertRaises(FileNotFoundError):evaluate(root)
