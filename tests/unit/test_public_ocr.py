import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluator.public_ocr import pilot


class PublicPilotTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'test.json'
        self.record = json.loads(pilot.EVIDENCE.read_bytes())
        self.rows = self.record['trials']

    def replay(self):
        self.path.write_text(json.dumps(self.record))
        return pilot.replay(self.path)

    def test_replay_retains_punctuation_and_negative_findings(self):
        self.assertEqual(pilot.sha(pilot.EVIDENCE),
                         'f408dbd8151cdccebc4547d189bafcb30f07598d669871b9efab1b545a59d65f')
        report = pilot.replay()
        for mode, edits in [('6', 6), ('11', 9)]:
            total = report['totals'][mode]
            self.assertEqual((total['reference_words'], total['word_edits'],
                              total['exact_match_cases']), (33, edits, 2))
        self.assertTrue(report['trials'][0]['prediction'].endswith('Round-Up'))
        self.assertFalse(report['trials'][2]['score']['exact_match'])

    def test_changed_plan_or_pdf_refused_before_rendering(self):
        self.path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'plan'):
            pilot.load_plan(self.path)
        with self.assertRaisesRegex(ValueError, 'PDF'):
            pilot.crops(self.path, pilot.load_plan())

    def test_failed_or_timed_out_call_suppresses_only_affected_mode(self):
        for code in [1, None]:
            self.rows[0]['returncode'] = code
            totals = self.replay()['totals']
            self.assertIsNone(totals['6'])
            self.assertEqual(totals['11']['word_edits'], 9)
        self.rows[0]['returncode'] = False
        with self.assertRaisesRegex(ValueError, 'exit code'):
            self.replay()

    def test_empty_success_counts_as_deletions(self):
        raw = b'level\ttext\n'
        self.rows[0].update(tsv=base64.b64encode(raw).decode(), tsv_sha256=pilot.digest(raw))
        self.assertEqual(self.replay()['trials'][0]['score']['word_edits'], 5)

    def test_missing_duplicate_or_reordered_calls(self):
        for rows in [self.rows[:-1], self.rows + self.rows[:1], self.rows[::-1],
                     [self.rows[1]] + self.rows[1:]]:
            self.record['trials'] = rows
            with self.assertRaises(ValueError):
                self.replay()

    def test_changed_payload_or_crop_binding(self):
        for key in ['tsv', 'stderr', 'png_sha256']:
            old = self.rows[0][key]
            self.rows[0][key] = 'YQ=='
            with self.assertRaises(ValueError):
                self.replay()
            self.rows[0][key] = old
