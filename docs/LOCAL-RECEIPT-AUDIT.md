# Local receipt decisions

The retained review desk shows masked word boxes and row retries. That is useful for locating a disputed number, but a reviewer still needs the original pixels and a durable record of the choice. This local workflow adds those two steps without changing OCR, the receipt rules, or the public demo.

## Try it with a fictional receipt

Use Python 3.12, Pillow, and an existing Tesseract installation with English data. Keep the evidence directory outside any published repository. The original image stays on your machine.

```sh
export PYTHONPATH=src
mkdir -p /tmp/pagebound-example
python - <<'PY'
from PIL import Image, ImageDraw, ImageFont
image = Image.new("RGB", (640, 260), "white")
draw = ImageDraw.Draw(image)
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 28)
for y, line in [(20, "DEMO SHOP"), (80, "ITEM             12.34"),
                (150, "TOTAL            12.34")]:
    draw.text((20, y), line, fill="black", font=font)
image.save("/tmp/pagebound-example/source.png")
PY
```

From the repository root (or using its absolute path in PYTHONPATH), run:

```sh
export PYTHONPATH="$PWD/src:$PWD"
python -m evaluator.receipt_review.local_audit prepare /tmp/pagebound-example/source.png /tmp/pagebound-example/evidence
```

Open the retained `evidence/review.html` and the numbered original-pixel crop PNGs. For CMYK JPEGs, crops use Pillow’s RGB conversion without resampling; the source and decoded raster digests still describe the original. If no label can be located, the crop contains the entire receipt. These files are private review materials. For the synthetic example the expected total is 1234 cents. Use the actual visible proposal and pixels before recording any decision.

```sh
python -m evaluator.receipt_review.local_audit record /tmp/pagebound-example/source.png /tmp/pagebound-example/evidence /tmp/pagebound-example/review.sqlite approve --reviewer fixture --test-assisted
python -m evaluator.receipt_review.local_audit audit /tmp/pagebound-example/source.png /tmp/pagebound-example/evidence /tmp/pagebound-example/review.sqlite > /tmp/pagebound-example/audit.json
```

## Check the full receipt

A row labeled TOTAL can precede a different amount due. To see the entire receipt alongside the proposal, prepare a separate private review directory with the same fictional image:

```sh
python -m evaluator.receipt_review.local_audit prepare /tmp/pagebound-example/source.png /tmp/pagebound-example/full --include-source
```

Open `full/review.html`. The expanded Full receipt section contains the **unmasked image**, including any sensitive text. Keep the HTML private. The PNG is built from the same verified pixels as the crops. It contains no camera metadata and needs no network connection. The default report and the public replay still show masked geometry.

Use `/tmp/pagebound-example/full` as the evidence directory for both `record` and `audit`. The report digest changes, so a decision from the crop-only review does not carry over. This option leaves the OCR proposal unchanged.

An operator can use `correct --cents 1234` if the proposal differs, or `reject` without a total. For an actual human decision, supply the operator's label and omit `--test-assisted`. No payment or bookkeeping record is written. Repeating the identical decision returns the original timestamp, while a conflicting decision on the same evidence raises an error.

## Export a batch

Both `evidence.json` and the batch manifest must use unique field names within each JSON object, including each crop. A repeated field stops recording or export even if its last value matches the original. Whitespace and field order can change without invalidating an approval.

Recording and export also require positive integer raster dimensions and integer crop bounds with positive area inside the declared raster. These checks validate the manifest's geometry; they do not decode images or compare crop pixels during export.

Keep a private JSON manifest beside the receipt files. Each entry names the original source and its retained evidence directory. Relative paths are resolved from the manifest's directory, not the working directory. For the example above, save the following as `/tmp/pagebound-example/batch.json`:

```json
[
  {"source": "source.png", "evidence": "evidence"}
]
```

```sh
python -m evaluator.receipt_review.local_audit audit-batch /tmp/pagebound-example/batch.json /tmp/pagebound-example/review.sqlite > /tmp/pagebound-example/batch-audit.json
```

The database must already exist and contain the review table. The output keeps manifest order, lists every receipt with its evidence digest and decision, and counts approvals, corrections, rejections and pending reviews. A pending row has a null decision, including when there is an older decision for different evidence. The exporter uses one read-only database snapshot. It refuses duplicate source bytes (including multiple versions of evidence for one receipt), changed evidence and invalid stored decisions instead of returning a partial batch. This is a private review-status report, not an accounting import.

## Verification and boundaries

```sh
PYTHONPATH=src python -m unittest discover -s tests/unit -p test_local_receipt_audit.py -v
PYTHONPATH=src python -m unittest discover -s tests/demo -p test_local_receipt_crops.py -v
```

On export, the tool checks that the stored decision belongs to the verified evidence. It rebuilds the decision using the same rules as the original write and requires an exact match to the stored JSON, including its canonical formatting. For example, an approval must have the proposed amount, and a rejection must have no accepted amount. A consistent rewrite of the entire record can still pass these checks.

The audit binds the exact source, decoded raster, OCR plan, extraction, crops, report and decision. Hashes detect changed bytes; they do not authenticate the receipt or prove the operator's judgment. SQLite is local and decisions are immutable through this command, not protected against someone directly modifying the database. No raw receipt, OCR text, or audit output is published. The generated fixture and mocked crop case are development checks, not a held-out accuracy evaluation or measured human-time study.
