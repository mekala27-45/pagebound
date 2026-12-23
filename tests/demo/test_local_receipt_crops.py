"""Source crop checks using generated pixels and a synthetic extraction result."""
from base64 import b64decode
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from pagebound.identity import file_digest
from evaluator.receipt_review import review_desk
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
            image.putpixel((12, 65), (30, 60, 90))  # Later amount due outside the total row.
            metadata = PngImagePlugin.PngInfo()
            metadata.add_text("Comment", "private camera note")
            image.save(source, pnginfo=metadata)
            case = ("Local receipt", file_digest(source),
                    [["TOTAL", "12.34"], [[1, 20, 31, 30], [60, 20, 95, 30]]],
                    {"size": (100, 80), "lines": []},
                    {"before": 1234, "after": 1234, "reason": "first_pass", "readings": []})
            with patch("evaluator.receipt_review.local_audit.shutil.which", return_value=str(engine)), patch(
                    "evaluator.receipt_review.local_audit.subprocess.check_output", return_value=b"synthetic version\n"), patch(
                    "evaluator.receipt_review.local_audit.review_desk.local", return_value=case):
                manifest = prepare(source, model, output)
                full = root / "full"
                expanded = prepare(source, model, full, include_source=True)
                with self.assertRaises(FileExistsError):
                    prepare(source, model, output)
            self.assertEqual(manifest["plan"]["model_sha256"], file_digest(model))
            self.assertEqual(verify(output, source)[1], manifest)
            self.assertEqual(manifest["crops"][0]["bounds"], [0, 15, 100, 35])
            with Image.open(output / "crop-1.png") as crop:
                self.assertEqual(crop.tobytes(), image.crop((0, 15, 100, 35)).tobytes())

            self.assertNotIn("data:image", (output / "review.html").read_text())
            self.assertEqual(expanded["crops"], manifest["crops"])
            self.assertEqual(expanded["proposal_cents"], manifest["proposal_cents"])
            self.assertNotEqual(verify(full, source)[0], verify(output, source)[0])
            report = full / "review.html"
            html = report.read_text(encoding="utf-8")
            self.assertIn("img-src data:", html)
            encoded = html.split('src="data:image/png;base64,')[1].split('"')[0]
            with Image.open(BytesIO(b64decode(encoded, validate=True))) as shown:
                self.assertEqual(shown.size, image.size)
                self.assertEqual(shown.convert("RGB").tobytes(), image.tobytes())
                self.assertNotIn("Comment", shown.info)
            report.write_text(html.replace(encoded, ""), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Review report changed"):
                verify(full, source)

    def test_cmyk_jpeg_exports_decoded_rgb_crop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "receipt.jpg"
            model = root / "eng.traineddata"
            engine = root / "engine"
            output = root / "desk"
            model.write_bytes(b"synthetic model")
            engine.write_bytes(b"synthetic engine")
            image = Image.new("CMYK", (100, 80), (0, 0, 0, 0))
            image.putpixel((3, 25), (12, 40, 90, 20))
            image.save(source, format="JPEG", icc_profile=b"synthetic CMYK profile")
            case = ("Local receipt", file_digest(source),
                    [["TOTAL", "12.34"], [[1, 20, 31, 30], [60, 20, 95, 30]]],
                    {"size": (100, 80), "lines": []},
                    {"before": 1234, "after": 1234, "reason": "first_pass", "readings": []})
            with patch("evaluator.receipt_review.local_audit.shutil.which", return_value=str(engine)), patch(
                    "evaluator.receipt_review.local_audit.subprocess.check_output", return_value=b"synthetic version\n"), patch(
                    "evaluator.receipt_review.local_audit.review_desk.local", return_value=case):
                manifest = prepare(source, model, output, include_source=True)
            self.assertEqual(manifest, verify(output, source)[1])
            self.assertEqual(manifest["source_sha256"], file_digest(source))
            bounds = manifest["crops"][0]["bounds"]
            self.assertEqual(bounds, [0, 15, 100, 35])
            with Image.open(source) as decoded, Image.open(output / "crop-1.png") as crop:
                self.assertEqual(decoded.mode, "CMYK")
                self.assertEqual(decoded.info["icc_profile"], b"synthetic CMYK profile")
                self.assertNotIn("icc_profile", crop.info)
                self.assertEqual(crop.mode, "RGB")
                self.assertEqual(crop.tobytes(), decoded.crop(bounds).convert("RGB").tobytes())

    def test_cmyk_local_row_retries_encode_rgb_before_scaling(self):
        header = b"level\tleft\ttop\twidth\theight\ttext\n"
        page_tsv = (header + b"5\t1\t20\t30\t10\tTOTAL\n"
                    b"5\t60\t20\t35\t10\t12.34\n"
                    b"5\t1\t50\t30\t10\tTOTAL\n"
                    b"5\t60\t50\t35\t10\t16.00\n")
        rows = [header + b"5\t2\t10\t60\t20\tTOTAL\n"
                b"5\t120\t10\t70\t20\t" + amount + b"\n"
                for amount in (b"12.34", b"16.00")]
        for mode in ("RGB", "CMYK"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source, model = root / "receipt.jpg", root / "eng.traineddata"
                model.write_bytes(b"synthetic model")
                image = Image.new("RGB", (100, 80), "white")
                image.putpixel((3, 25), (12, 40, 90))
                profile = f"synthetic {mode} profile".encode()
                image.convert(mode).save(source, format="JPEG", icc_profile=profile)
                with patch("evaluator.receipt_review.review_desk.shutil.which", return_value="tesseract"), patch(
                        "evaluator.receipt_review.review_desk.subprocess.check_output",
                        side_effect=[page_tsv, *rows]) as ocr:
                    case = review_desk.local(source, model)
                self.assertEqual(ocr.call_count, 3)
                self.assertEqual(ocr.call_args_list[0].kwargs["input"], source.read_bytes())
                self.assertEqual(case[1], file_digest(source))
                self.assertEqual(case[4]["reason"], "competing_totals")
                self.assertIsNone(case[4]["after"])
                with Image.open(source) as decoded:
                    for call, line in zip(ocr.call_args_list[1:], case[3]["lines"], strict=True):
                        bounds = line["bounds"]
                        expected = decoded.crop(bounds).convert("RGB").resize(
                            (200, 40), Image.Resampling.BICUBIC)
                        with Image.open(BytesIO(call.kwargs["input"])) as png:
                            self.assertEqual(png.mode, "RGB")
                            self.assertEqual(png.size, (200, 40))
                            if mode == "RGB":
                                self.assertEqual(png.info["icc_profile"], profile)
                            else:
                                self.assertNotIn("icc_profile", png.info)
                            self.assertEqual(png.tobytes(), expected.tobytes())

    def test_public_demo_cannot_include_source_pixels(self):
        with self.assertRaisesRegex(ValueError, "single local receipt"):
            review_desk.render([("example", {"after": None})], demo=True, source_png=b"private")


if __name__ == "__main__":
    unittest.main()
