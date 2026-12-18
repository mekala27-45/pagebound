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

class CropModeTests(unittest.TestCase):
    def test_invalid_mode_fails_before_lookup_or_writes(self):
        from unittest.mock import patch
        from scripts import probe_crop_ocr as probe
        for value in (True, 6.0, '11', 0, 3, 12, None):
            with self.subTest(value=value), patch.object(probe.shutil,'which') as lookup:
                with self.assertRaises(ContractError): probe.run('unused','unused',psm=value)
                lookup.assert_not_called()

    def test_default_and_sparse_mode_reach_engine_and_receipt(self):
        import json
        import tempfile
        import subprocess
        from unittest.mock import patch
        from scripts import probe_crop_ocr as probe
        for requested,expected in ((None,6),(11,11)):
            with self.subTest(psm=requested), tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                (root/'eng.traineddata').write_bytes(b'authored mock model')
                executable=root/'tesseract';executable.write_bytes(b'mock executable')
                def fake_review(output, query, export_crops):
                    folder=output/'crops';folder.mkdir(parents=True)
                    image=folder/'crop.png';image.write_bytes(b'authored mock image')
                    crop={'file':'crop.png','sha256':probe.file_digest(image),'crop_frame':FRAME}
                    (folder/'manifest.json').write_text(json.dumps({'crops':[crop]}))
                    return {'matches':[{'text':'context only'}]}
                responses=[subprocess.CompletedProcess([],0,stdout='mock version\n'),
                           subprocess.CompletedProcess([],0,stdout=(HEADER+'5\t1\t2\t10\t12\t95\tpressure\n').encode(),stderr=b'')]
                with patch.object(probe.shutil,'which',return_value=str(executable)), \
                     patch.object(probe,'review',side_effect=fake_review), \
                     patch.object(probe.subprocess,'run',side_effect=responses) as process:
                    kwargs={} if requested is None else {'psm':requested}
                    receipt=probe.run(root/'out',root,**kwargs)
                self.assertEqual(receipt['psm'],expected)
                command=process.call_args.args[0]
                self.assertEqual(command[command.index('--psm')+1],str(expected))
                self.assertEqual(receipt['words'][0]['polygon'],[[61,82],[71,82],[71,94],[61,94]])
                self.assertEqual(receipt['raw_tsv_sha256'],probe.file_digest(root/'out/ocr.tsv'))

    def test_cli_rejects_unsupported_mode(self):
        import subprocess
        root=Path(__file__).resolve().parents[2]
        result=subprocess.run([sys.executable,str(root/'scripts/probe_crop_ocr.py'),
                               '--output','unused','--tessdata','unused','--psm','3'],capture_output=True,text=True)
        self.assertEqual(result.returncode,2)
        self.assertIn('invalid choice',result.stderr)

    def test_retained_sparse_words_bind_to_source_page(self):
        import json
        from scripts import probe_crop_ocr as probe
        root=Path(__file__).resolve().parents[2]
        folder=root/'artifacts/crop-ocr/2026-12-12/sparse-table'
        receipt=json.loads((folder/'receipt.json').read_text())
        self.assertEqual(receipt['psm'],11)
        self.assertEqual(probe.file_digest(folder/'ocr.tsv'),receipt['raw_tsv_sha256'])
        self.assertEqual(probe.file_digest(folder/'stderr.txt'),receipt['stderr_sha256'])
        self.assertEqual(probe.file_digest(folder/'crop-manifest.json'),receipt['crop_manifest_sha256'])
        words=map_words((folder/'ocr.tsv').read_text(),receipt['crop']['crop_frame'])
        self.assertEqual(words,receipt['words'])
        self.assertEqual(len(words),7)
        report=json.loads((folder/'review.json').read_text())
        manifest=json.loads((folder/'crop-manifest.json').read_text())
        self.assertIn(receipt['crop'],manifest['crops'])
        match=report['matches'][0]
        for word in words:
            for x,y in word['polygon']:
                self.assertTrue(0 <= x <= match['image_width'])
                self.assertTrue(0 <= y <= match['image_height'])
        old=json.loads((root/'artifacts/crop-ocr/2026-12-09/table/receipt.json').read_text())
        self.assertEqual(receipt['crop']['sha256'],old['crop']['sha256'])
        self.assertEqual(receipt['model_sha256'],old['model_sha256'])
