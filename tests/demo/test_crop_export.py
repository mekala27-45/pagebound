"""Actual raster export checks using the retained learned probe."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from PIL import Image
from scripts.demo_layout_review import run
from scripts.export_review_crops import export_crops
from pagebound.identity import ContractError, digest, file_digest


class CropExportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.report = run(self.root / 'review', 'pressure')
        self.raster = self.root / 'review/probe-digital.png'

    def test_real_crop_pixels_and_receipt_match_source(self):
        output = self.root / 'crops'
        manifest = export_crops(self.report, self.raster, output)
        self.assertEqual(manifest, json.loads((output / 'manifest.json').read_text()))
        self.assertEqual(manifest['report_digest'], digest(self.report))
        self.assertTrue(manifest['crops'])
        with Image.open(self.raster) as full:
            for row in manifest['crops']:
                self.assertEqual(file_digest(output / row['file']), row['sha256'])
                with Image.open(output / row['file']) as actual, full.crop(row['crop_frame']['raster_bounds']) as expected:
                    self.assertEqual(actual.size, expected.size)
                    self.assertEqual(actual.tobytes(), expected.tobytes())
        with self.assertRaises(FileExistsError):
            export_crops(self.report, self.raster, output)

    def test_repeat_demo_does_not_overwrite_previous_report(self):
        target = self.root / "repeat"
        run(target, "pressure", export_crops=True)
        original = (target / "review.json").read_bytes()
        with self.assertRaises(FileExistsError):
            run(target, "voltage", export_crops=True)
        self.assertEqual((target / "review.json").read_bytes(), original)

    def test_changed_raster_rejected_before_writing(self):
        self.raster.write_bytes(self.raster.read_bytes() + b'changed')
        with self.assertRaises(ContractError):
            export_crops(self.report, self.raster, self.root / 'crops')
        self.assertFalse((self.root / 'crops').exists())

    def test_invalid_later_match_leaves_no_partial_export(self):
        for field, value in [('render_digest', 'f'*64), ('source_digest', 'f'*64),
                             ('image_width', 1), ('polygon', [[-1,0],[1,0],[1,1],[-1,1]])]:
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                bad = copy.deepcopy(report['matches'][0]);bad[field] = value
                report['matches'].append(bad)
                with self.assertRaises(ContractError):
                    export_crops(report, self.raster, self.root / 'bad')
                self.assertFalse((self.root / 'bad').exists())

    def test_empty_query_match_exports_no_invented_crop(self):
        report = run(self.root / 'empty', 'voltage')
        manifest = export_crops(report, self.root / 'empty/probe-digital.png', self.root / 'no-crops')
        self.assertEqual(manifest['crops'], [])
        self.assertFalse(list((self.root / 'no-crops').glob('*.png')))

    def test_cli_flag_creates_crop_manifest(self):
        import subprocess
        result = subprocess.run([sys.executable, 'scripts/demo_layout_review.py', '--export-crops',
                                 '--output', str(self.root / 'cli')], cwd=ROOT,
                                capture_output=True, text=True, check=True, timeout=30)
        report = json.loads(result.stdout)
        manifest = json.loads((self.root / 'cli/crops/manifest.json').read_text())
        self.assertEqual(len(manifest['crops']), len(report['matches']))
        self.assertFalse(manifest['fresh_model_inference'])
