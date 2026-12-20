import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from evaluator.ocr_comparison import compare

HEADER = b'level\ttext\n'


class OCRComparisonTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(compare.HERE/'inputs',self.root/'inputs')
        shutil.copy(compare.HERE/'plan.json',self.root/'plan.json')
        self.plan_path = self.root/'plan.json'
        self.plan_hash = compare.sha(self.plan_path)
        self.plan = json.loads(self.plan_path.read_text())
        self.output = self.root/'out'

    def fake_run(self, results=None):
        original_sha = compare.sha
        def digest(path):
            if str(path) == '/fake/tesseract': return self.plan['engine_sha256']
            if Path(path).name == 'eng.traineddata': return self.plan['model_sha256']
            return original_sha(path)
        version = subprocess.CompletedProcess([],0,stdout='tesseract 5.5.0\n',stderr='')
        outcomes = results or [subprocess.CompletedProcess([],0,stdout=HEADER,stderr=b'') for _ in range(8)]
        with patch.object(compare.shutil,'which',return_value='/fake/tesseract'), \
             patch.object(compare,'sha',side_effect=digest), \
             patch.object(compare.subprocess,'run',side_effect=[version]+outcomes) as process:
            report = compare.run(self.plan_path,self.plan_hash,self.root/'model',self.output)
        return report,process

    def test_empty_success_is_scored_and_all_fixed_commands_run_once(self):
        report,process = self.fake_run()
        self.assertEqual(process.call_count,9)  # Version check plus eight OCR calls.
        self.assertEqual(len(report['cases']),8)
        for mode in ('6','11'):
            summary = report['summary'][mode]
            self.assertEqual(summary['failed_cases'],0)
            self.assertEqual(summary['score']['micro_word_error_rate'],1)
            self.assertEqual(summary['score']['exact_match_cases'],0)
        for call in process.call_args_list[1:]:
            command = call.args[0]
            self.assertEqual(command[-1],'tsv')
            self.assertEqual(call.kwargs['timeout'],30)
            self.assertEqual(call.kwargs['env']['OMP_THREAD_LIMIT'],'1')
            self.assertNotIn('reference',' '.join(command))
        with self.assertRaises(FileExistsError): self.fake_run()

    def test_failure_and_timeout_preserved_without_mode_score(self):
        results = [subprocess.CompletedProcess([],0,stdout=HEADER,stderr=b'') for _ in range(8)]
        results[0] = subprocess.CompletedProcess([],2,stdout=b'partial',stderr=b'engine error')
        results[1] = subprocess.TimeoutExpired('tesseract',30,output=b'partial timeout',stderr=b'slow')
        report,_ = self.fake_run(results)
        self.assertEqual([r['status'] for r in report['cases'][:2]],['failed','timeout'])
        for mode in ('6','11'):
            self.assertEqual(report['summary'][mode]['failed_cases'],1)
            self.assertIsNone(report['summary'][mode]['score'])
        self.assertEqual((self.output/'heading-pressure-psm11.tsv').read_bytes(),b'partial timeout')

    def test_changed_plan_and_image_fail_before_model(self):
        with self.assertRaisesRegex(ValueError,'Plan digest'):
            compare.load_plan(self.plan_path,'0'*64)
        image = self.root/'inputs/heading-pressure.png'
        image.write_bytes(image.read_bytes()+b'changed')
        with patch.object(compare.subprocess,'run') as process:
            with self.assertRaisesRegex(ValueError,'Input image'):
                compare.run(self.plan_path,self.plan_hash,self.root/'model',self.output)
            process.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_missing_or_duplicate_trial_and_raw_tampering_refused(self):
        self.fake_run()
        receipt_path = self.output/'receipt.json'
        original = receipt_path.read_bytes()
        for mutation in ('missing','duplicate','identity','status'):
            receipt = json.loads(original)
            if mutation == 'missing': receipt['trials'].pop()
            if mutation == 'duplicate': receipt['trials'][1] = receipt['trials'][0]
            if mutation == 'identity': receipt['model_sha256'] = '0'*64
            if mutation == 'status': receipt['trials'][0]['returncode'] = True
            compare.write_json(receipt_path,receipt)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                compare.evaluate(self.plan_path,self.plan_hash,self.output)
        receipt_path.write_bytes(original)
        raw = self.output/'heading-pressure-psm6.tsv'
        raw.write_bytes(b'altered')
        with self.assertRaisesRegex(ValueError,'Raw evidence'):
            compare.evaluate(self.plan_path,self.plan_hash,self.output)
        raw.unlink()
        with self.assertRaises(FileNotFoundError):
            compare.evaluate(self.plan_path,self.plan_hash,self.output)

    def test_signs_and_units_survive_tsv_parsing(self):
        raw = HEADER+b'5\t-14\n5\tkPa\n1\tignored\n'
        self.assertEqual(compare.prediction(raw),'-14 kPa')
        self.assertEqual(compare.score_text('-14 kPa',compare.prediction(raw))['word_edits'],0)
        self.assertEqual(compare.score_text('-14 kPa','14 kpa')['word_edits'],2)
        for invalid in (b'',b'bad\tcolumns\n',HEADER+b'5\n'):
            with self.subTest(raw=invalid), self.assertRaises(ValueError):compare.prediction(invalid)

    def test_replay_requires_no_engine_and_is_repeatable(self):
        report,_ = self.fake_run()
        with patch.object(compare.subprocess,'run',side_effect=AssertionError('No inference')):
            self.assertEqual(report,compare.evaluate(self.plan_path,self.plan_hash,self.output))
            self.assertEqual(report,compare.evaluate(self.plan_path,self.plan_hash,self.output))

    def test_malformed_success_is_not_counted_as_empty(self):
        results = [subprocess.CompletedProcess([],0,stdout=b'not tsv',stderr=b'') for _ in range(8)]
        with self.assertRaisesRegex(ValueError,'TSV columns'): self.fake_run(results)
        receipt = json.loads((self.output/'receipt.json').read_text())
        self.assertEqual(len(receipt['trials']),8)

    def test_retained_comparison_replays_without_local_model(self):
        folder = ROOT/'artifacts/ocr-comparison/2026-12-11'
        plan = compare.HERE/'plan.json'
        with patch.object(compare.subprocess,'run',side_effect=AssertionError('No inference')):
            actual = compare.evaluate(plan,'cc89f5319bc0e68c6b45dd5bbefac4448d2666cb5112c787e4e7da1030837358',folder)
        self.assertEqual(actual,json.loads((folder/'score.json').read_text()))
        self.assertEqual(actual['summary']['6']['score']['word_edits'],14)
        self.assertEqual(actual['summary']['11']['score']['word_edits'],0)
        self.assertEqual(len(actual['cases']),8)
