# Inspect a second reading of a receipt total

A bookkeeper can see 10.00 next to both SUB TOTAL and GRAND TOTAL.
Agreement on the digits alone does not identify which row the model read.
The desk shows the first reading, the second reading and the page location
of each retry. All amounts are suggestions. The desk cannot approve or
export transactions.

## Open the six-receipt demo

Run from the project root with Python 3.12. Replay uses the standard library.

```sh
python -m evaluator.receipt_review.review_desk > desk.html
```

Open the HTML offline. Select X51005442378 and switch between the two rows.
The amber strip follows the selected line. Both rereads contain 10.00 but
their boxes overlap. The rule leaves the receipt for review. Select
X51005746140 to see a quantity row and a second strip where OCR returned
no words. Uncheck the filter to see the two first-pass proposals.

The diagram uses OCR boxes. Teal marks the original label. The darker
outlines in each strip map reread boxes back to the source page. Dots
represent masked text. The integer 1 stands for **any** bare count.
Check the original image before using any amount.

## Try one local image

Use an upright, single-page JPEG or PNG, Tesseract 5 with English data on
PATH and Pillow (tested with 13.0.0). The model path below is the Linux
default. Override it with your own eng.traineddata path if needed.

```sh
python -m evaluator.receipt_review.review_desk --image receipt.jpg \
  --model /usr/share/tesseract-ocr/5/tessdata/eng.traineddata > local.html
```

No network or database is required. The local HTML contains geometry,
amounts, a small label vocabulary and evidence hashes. Keep it private.
It excludes image pixels and raw OCR text. The parser expects English
labels and two-decimal prices, optionally with RM. Inputs are limited to
12 MB, 12 megapixels and 8192 pixels per side. A first-pass engine error
stops processing. A failed retry blocks the suggestion.

## What the second pass costs

The [protocol](../evaluator/receipt_review/ROW-RETRY.md) schedules a
single-line reread only after abstention. It caps retries at three per
receipt and requires the new label to overlap its source. The second
reading uses the same model on an enlarged region. The two readings
are correlated.

| Six selected SROIE training receipts | Exact | Wrong | Unresolved | Unknown reference | Extra calls |
|---|---:|---:|---:|---:|---:|
| Full-page context | 2 | 0 | 4 | 0 | 0 |
| With row retry | 2 | 0 | 4 | 0 | 8 |

The retries processed 1,116,688 additional pixels. Five strips lacked a
readable complete row, two failed the layout check and one was a quantity
row. No total changed. This result gives no reason to enable retries by
default. The [six deliberately selected cases](SROIE-CONTEXT-OCR-2026-12-19.md)
already had known outcomes. No holdout, latency or reviewer-time claim.

## Reproduce

```sh
python -m evaluator.receipt_review.row_retry > result.json
diff -u artifacts/receipt-review/2026-12-19-row-results.json result.json
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_row_retry.py'
```

Replay binds the [masked strips](../artifacts/receipt-review/2026-12-19-row-retry.json)
to the protocol, pipeline and first-pass archive. The desk verifies the
published strip archive digest. The scoring command also accepts a new
capture via `--archive` and reports its digest for comparison. For fresh
inference, obtain the six verified JPEGs as described in the selection
note, then use the pinned engine and model with Pillow 13.0.0.

```sh
python -m evaluator.receipt_review.row_retry --capture outputs/context --archive outputs/strips.json
python -m evaluator.receipt_review.row_retry --archive outputs/strips.json
```

Huang et al., ICDAR 2019 SROIE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
via [jsdnrs viewer derivatives](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE/tree/bffe40c26759f3376ec2b3ae9031dbba54cd587c).
Codex implemented and tested the desk and ran local Tesseract 5.5.0 on
the eight strips. The original images and full OCR text stay local.
