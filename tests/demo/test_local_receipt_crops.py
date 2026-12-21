"""Source crop checks using generated pixels and a synthetic extraction result."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from pagebound.identity import file_digest
from evaluator.receipt_review.local_audit import prepare, verify


class LocalReceiptCropTests(unittest.TestCase):
    def test_prepare_exports_original_row_and_binds_model_and_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, model, engine, output = (root / x for x in ("receipt.png", "eng.traineddata", "engine", "desk"))
            model.write_bytes(b"synthetic model")
            engine.write_bytes(b"synthetic engine")
            image = Image.new("RGB", (100, 80), "white")
            image.putpixel((3, 25), (12, 40, 90))
            image.save(source)
            case = ("Local receipt", file_digest(source),
                    [["TOTAL", "12.34"], [[1, 20, 31, 30], [60, 20, 95, 30]]],
                    {"size": (100, 80), "lines": []},
                    {"before": 1234, "after": 1234, "reason": "first_pass", "readings": []})
            with patch("evaluator.receipt_review.local_audit.shutil.which", return_value=str(engine)), patch(
                    "evaluator.receipt_review.local_audit.subprocess.check_output", return_value=b"synthetic version\n"), patch(
                    "evaluator.receipt_review.local_audit.review_desk.local", return_value=case):
                manifest = prepare(source, model, output)
                with self.assertRaises(FileExistsError):
                    prepare(source, model, output)
            self.assertEqual(manifest["plan"]["model_sha256"], file_digest(model))
            self.assertEqual(verify(output, source)[1], manifest)
            self.assertEqual(manifest["crops"][0]["bounds"], [0, 15, 100, 35])
            with Image.open(output / "crop-1.png") as crop:
                self.assertEqual(crop.tobytes(), image.crop((0, 15, 100, 35)).tobytes())


if __name__ == "__main__":
    unittest.main()
