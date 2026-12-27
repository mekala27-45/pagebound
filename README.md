# Pagebound

**Would you enter 30,000 or 25,000 rupiah from the same receipt?**

One amount follows TOTAL in the text returned by the reader. The other sits
beside TOTAL on the page. Both scores round to 1.000. Switch between the
two views to see why reading order matters.

[Try the receipt demo](https://mekala27-45.github.io/writing/pagebound-receipt-totals#receipt-review) · [Read the case study](https://mekala27-45.github.io/writing/pagebound-receipt-totals) · [Explore the implementation](https://github.com/mekala27-45/pagebound/pull/1)

The browser examples use synthetic boxes. They run locally without uploading a receipt.
The [review queue](https://github.com/mekala27-45/pagebound/blob/ad59b33733a94657b8e21d308fb8bddd5c1ce84a/docs/RECEIPT-QUEUE-2026-12-16.md) uses archived OCR output from a separate set of CORD v2 receipts.

## When should the reader ask for help?

On [32 held-out receipts](https://github.com/mekala27-45/pagebound/blob/ad59b33733a94657b8e21d308fb8bddd5c1ce84a/docs/RECEIPT-REVIEW-2026-12-14.md), the simpler rule selected one wrong total. Adding checks for position, recognition confidence and payment details sent five more receipts to review.

| Rule | Correct totals | Incorrect totals | Sent to review |
| --- | ---: | ---: | ---: |
| Take the next box after TOTAL | 19 | 1 | 12 |
| Check the row, scores and payment | 15 | 0 | 17 |

A different test exposed a limit. With [Tesseract on eight new SROIE receipts](https://github.com/mekala27-45/pagebound/blob/ad59b33733a94657b8e21d308fb8bddd5c1ce84a/docs/SROIE-OCR-2026-12-18.md), both methods sent every case to review. Five lacked a unique total label. Neither method produced a total to grade.

## Test a reviewer workflow

[Run the two-person receipt exercise](docs/RECEIPT-TRIAL.md) on 12 fictional receipts.
Each person sees a different half with OCR assistance. Compare incorrect entries,
corrections and unresolved totals on the same images. The exercise runs offline.

## Reproduce the receipt examples

The original implementation is in [PR #1](https://github.com/mekala27-45/pagebound/pull/1). Use Python 3.12 and the revision below. The two test files run offline with the standard library.

```sh
git clone https://github.com/mekala27-45/pagebound.git
cd pagebound
git checkout ad59b33733a94657b8e21d308fb8bddd5c1ce84a
python -m unittest tests.unit.test_receipt_review tests.unit.test_receipt_queue
```

To inspect the archived example, run the following command from the same checkout with a fresh output directory. It downloads the pinned development data. Open `outputs/review/index.html` and look for `validation_097`.

```sh
python -m evaluator.receipt_review.queue outputs/review --fetch
```

## Project scope

Document evidence workbench with source-bound geometry, OCR, and independent multimodal evaluation. Build in progress.

Pagebound helps document reviewers locate the source region behind extracted text
and tables. The current local demo searches a retained learned Docling extraction
of an authored synthetic pressure table and returns its page, polygon, table
headers, and exact source/extraction digests. It does not generate an answer or
grade whether the evidence supports a claim.

## Try the local evidence review

Use Python 3.12 on the `codex/pagebound-recovery` draft branch:

```sh
python -m pip install pypdfium2==5.13.0 pillow==13.0.0
python scripts/demo_layout_review.py --query "SYN-PROBE pressure"
python scripts/demo_layout_review.py --query "voltage" --output outputs/no-match
```

The first command writes `outputs/layout-review/review.json` and a source raster
`probe-digital.png`. Its top match is the table containing SYN-PROBE, with six
cells and header ancestry. The second query has no matching evidence and returns
`insufficient_evidence`. Paths are local; nothing is uploaded. The script verifies
the retained model receipts and source hashes before using them.

This is **replay of recorded model output**, not fresh inference. The authored
probe is synthetic, is not held-out data, and contributes zero benchmark trials.
BM25 ranks the extracted regions; relevance scores are not confidence or proof
of correctness. The parser, source mapping and raster creation run locally.
The demo needs no model download, API key, database or hosted service.

## Page mapping contract

`normalize_document(document, render)` accepts only the one-based converted page
matching `render["physical_page_index"] + 1`. For a separately converted page,
explicitly pass `converted_page_number=1`; its original source page identity is
preserved. The mapping is included in region identity. Unknown/malformed page
numbers fail validation. For scans created by `render_packets`, bottom-left
coordinates use the expanded scan PDF height, not the original page height.

For an independently converted, axis-aligned crop, pass an explicit frame:

```python
rows = normalize_document(
    document, render, converted_page_number=1,
    crop_frame={"width": 50, "height": 50, "raster_bounds": [60, 80, 160, 180]},
)
```

`width` and `height` are the converter's crop coordinate dimensions;
`raster_bounds` are top-left pixel bounds in the original page image. The
adapter validates boxes inside the crop, applies scale and offset, and includes
the frame in each region identity. Source page and raster digests stay bound to
the original page. Raw table-cell boxes stay in their exported coordinate frame.
Do not use this option for already page-mapped output, including Docling's
assembled crop-pipeline output. Padded canvases, rotation and perspective
within a crop require separate mappings and are not supported by this option.

Run `python scripts/demo_crop_mapping.py` for a dependency-free, two-page
coordinate example. It is an **authored simulation**, not fresh model output or
admission-ready evidence. See [the crop mapping note](docs/CROP-MAPPING-2026-12-07.md).

## Checks and limitations

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
```

The dependency-free contracts do not require the PDF renderer. The demo checks do.
Fresh model comparison, the independent public-document benchmark, live hosting
and final release remain incomplete. Existing evidence and evaluation plans are
preserved. See [the implementation and validation note](docs/LAYOUT-REVIEW-2026-12-05.md)
and [retained model probe evidence](docs/PROBES.md).

Layout normalization now rejects missing or unknown coordinate origins,
nonfinite or boolean coordinates, and polygons outside their bound raster before
indexing. See the [geometry validation note](docs/LAYOUT-VALIDATION-2026-12-06.md)
for reproduction of that earlier change. Explicit axis-aligned crop mapping is
now available as described above.

## Export evidence images locally

```sh
python scripts/demo_layout_review.py --query "SYN-PROBE pressure" --export-crops --output outputs/crop-review
```

Use a fresh output directory. In addition to the existing JSON report and raster,
this writes `crops/crop-1.png` (and any other matched regions) and `crops/manifest.json`.
The manifest binds each exact PNG to the report, original raster, source and
region, and includes its pixel crop frame. All matches are checked before any
crop is written. A no-match query writes an empty manifest, not a fallback image.
Existing exports are not overwritten. This uses retained model output, with no
new inference. Crops enclose the evidence polygon and may include surrounding
pixels; they do not prove the extracted text is correct. See the
[crop export validation note](docs/CROP-EXPORT-2026-12-08.md).

## Optional fresh local OCR probe

If Tesseract and its English traineddata are already installed:

```sh
python scripts/probe_crop_ocr.py --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/table-ocr
python scripts/probe_crop_ocr.py --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/heading-ocr --crop-index 1
```

Adjust the tessdata path for your system and use new output directories. Each
command processes one verified exported crop with one CPU thread and a 30-second
OCR timeout. Raw TSV, stderr and a receipt preserve the model/executable hashes,
settings, crop identity and mapped word polygons. Nothing is downloaded.
The December 9 local probe found no words in the table crop and two words,
`PROBE ONLY`, in the heading crop. These are synthetic smoke results, not a
model benchmark. See [the probe note](docs/CROP-OCR-2026-12-09.md).

## Score the retained OCR probe without rerunning a model

```sh
python evaluator/crop_ocr.py
```

This evaluator checks pinned receipts and raw TSV hashes, then compares OCR text
with the original PDF-authoring strings. The table missed all seven reference
words; the two-word heading matched exactly. Across these two synthetic crops,
there are seven word edits over nine reference words. These are retrospective
smoke scores, not held-out accuracy. Signs, punctuation and case are preserved.
Use `--output PATH` to save to a new file without overwriting an earlier score.
See [the scoring note](docs/CROP-SCORING-2026-12-10.md).

## Replay a fixed OCR segmentation comparison

```sh
python evaluator/ocr_comparison/compare.py score --plan-sha256 cc89f5319bc0e68c6b45dd5bbefac4448d2666cb5112c787e4e7da1030837358 --output artifacts/ocr-comparison/2026-12-11
```

This standard-library command verifies and scores eight retained OCR calls on
four new synthetic images. Inputs, labels and settings were committed before
inference. Uniform-block mode missed both ruled tables (14 word edits / 24
reference words); sparse-text mode matched all four cases (0 / 24). These are
small synthetic results, not production accuracy or table-structure scores.
Failed calls and valid empty recognition remain distinct. See the
[protocol](docs/OCR-COMPARISON-PROTOCOL-2026-12-11.md) and
[results with fresh-run instructions](docs/OCR-COMPARISON-RESULTS-2026-12-11.md).

For sparse text on an exported source-bound crop, explicitly select mode 11:

```sh
python scripts/probe_crop_ocr.py --psm 11 --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/sparse-table
```

Mode 6 remains the default. Only modes 6 and 11 are accepted, and the receipt
records the actual selected mode. Each invocation needs a new output directory;
there is no automatic fallback or overwrite of earlier evidence. The December 12
integration smoke run recovered seven words from the original synthetic table
crop and mapped them to its source page. This is not an independent accuracy
benchmark. See [the integration note](docs/SPARSE-CROP-2026-12-12.md).

## Replay the public table pilot

Run `python -m evaluator.public_ocr.pilot` from the repository root with Python
3.12. It prints the expected and recognized rows, word edits and mode totals
using the retained evidence. No PDF, model, network or extra packages required.

On four crops from one USDA report, default mode 6 made 6 word edits per 33
reference words and sparse mode 11 made 9. Both transcribed two crops exactly.
The Iowa prices show why a spacing error can count as multiple word edits.
See the [paired results and reproduction steps](docs/PUBLIC-OCR-2026-12-13.md).

## Inspect receipt totals offline

```sh
python -m evaluator.receipt_review.review_desk > desk.html
```

Open `desk.html` and select X51005442378. Switch between the two readings
of 10.00 to see why the receipt still needs review. This Python 3.12 demo
uses masked training data and needs no downloads. The [review desk](docs/RECEIPT-DESK.md)
also supports fresh local OCR on one JPEG or PNG.

## Review receipt totals before export

```sh
python -m evaluator.receipt_review.run test outputs/receipts --fetch
```

Inspect `guarded.json` for OCR boxes and review reasons, and `staged.csv`
for accepted totals. This replays archived RapidOCR predictions on 32 CORD v2
receipts. The guarded rule caught one wrong export at the cost of five extra
manual reviews. [Results, attribution and offline instructions](docs/RECEIPT-REVIEW-2026-12-14.md).

[Confidence or payment checks?](docs/RECEIPT-ABLATION-2026-12-15.md)
Replay the remaining 68 receipts with the same boxes across three policies.
The confidence check missed one wrong total. Payment reconciliation caught it
and the full policy added three net reviews.

```sh
python -m evaluator.receipt_review.ablation outputs/ablation --fetch
```

### Inspect a disagreement locally

```sh
python -m evaluator.receipt_review.queue outputs/review --fetch
```

Open `outputs/review/index.html` and find `validation_097`. Compare the next
OCR box with the amount to the right of the total label. This read-only
[review queue](docs/RECEIPT-QUEUE-2026-12-16.md) uses archived CORD development
data. It exports no transactions.

[Independent SROIE geometry pilot](docs/SROIE-2026-12-17.md) · 32 receipts.
Reading across the row recovered three more exact totals. Both methods also
picked the same wrong amount once. The comparison uses annotated boxes and
text and leaves export decisions unchanged.

```sh
python -m evaluator.receipt_review.sroie --fetch
```

[Replay Tesseract word boxes](docs/SROIE-OCR-2026-12-18.md) on eight new
receipts and four separate diagnostics. Both rules abstained on all eight
holdout receipts. Five lacked a unique total label. The replay uses stored
word boxes and downloads only the annotations.

```sh
python -m evaluator.receipt_review.sroie_ocr --fetch
```

[Compare whole-row grouping](docs/SROIE-GROUPS-2026-12-18.md) on 626
training receipts. Grouping raised exact totals from 178 to 189 on
annotated boxes but also raised wrong proposals from four to seven.
The experiment stays separate from export decisions.

```sh
python -m evaluator.receipt_review.word_groups --fetch
```
