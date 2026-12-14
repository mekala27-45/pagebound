# Which receipts need a second look?

A bookkeeper wants a total in whole Indonesian rupiah and a way to inspect
the OCR evidence. The old word-error report treats separator spacing as edits
and cannot identify a wrong amount in a staged export. This pilot separates
the recognized text, the decision and the reference check.

## Reproduce with Python 3.12

From the draft branch root, use a new output directory for each invocation.

```sh
python -m evaluator.receipt_review.run test outputs/receipts --fetch
PYTHONPATH=src python -m unittest discover -s tests/unit -p test_receipt_review.py
```

For direct test discovery set PYTHONPATH=src. The first command downloads two
small pinned JSONL files (about 305 KB combined) from GitHub on first use.
To run offline, place the exact [archive](https://github.com/Palakshchat15/doc-ai-receipts/tree/91300ba8a852cb0c2d10407abcbe39c9f2632bd3/data)
files ocr/test.jsonl and gold/test.jsonl in outputs/cord as test-ocr.jsonl
and test-gold.jsonl, preserving CRLF. Omit --fetch. This is the path tested
locally with GitHub-supplied bytes. No model downloads or external writes.

Read guarded.json for each decision, reason, original OCR index, text and
pixel quad. Inspect baseline.json alongside it. Only accepted guarded rows
enter staged.csv. Reference totals are joined for evaluation after writing
the CSV. No source images ship with the pilot. A box refers to the original
receipt frame, and matching the reference does not prove correct localization.

## Observed result

[Protocol and attribution](../evaluator/receipt_review/PROTOCOL.md) ·
[Aggregate](../artifacts/receipt-review/2026-12-14.json) ·
[Paired decisions](../artifacts/receipt-review/paired.csv)

| Rule | Exact accepted | Wrong accepted | Manual review | Median CPU per decision |
| --- | ---: | ---: | ---: | ---: |
| Next box after total | 19 | 1 | 12/32 (37.5%) | 126 µs |
| Position and payment checks | 15 | 0 | 17/32 (53.1%) | 117 µs |

The assistant evaluated the same 32 held-out CORD v2 records with both
rules after freezing them on 100 validation records. The archived RapidOCR
predictions and normalized references come from Palakshchat15. One of 32
had no reference total and both policies referred it for review. Counts of
exact accepted totals therefore use 31 labeled receipts. The incorrect
fractions among staged rows were 1/20 and 0/15.

* On test_014 the next box read 28435 against a reference of 281435.
  Low confidence sent it to review. No digit was silently inserted.
* On test_015 reading order was misleading. Cash of 70,000 minus change
  of 7,000 confirmed the spatial candidate of 63,000.
* Six baseline accepts moved to review, including five correct rows.
  One baseline review became a correct accept. Two guarded accepts used
  payment confirmation, including one that both policies got right.

The decision cost was five additional reviews for one fewer observed
incorrect export. The low-confidence veto caught that error. This sample
cannot establish that fallback alone improved accuracy or that future
exports are safe. CPU timing excludes prior OCR and I/O. A single paired
pass is too small to infer a speed advantage. No Tesseract default changed.

[Docling v2.159.0](https://github.com/docling-project/docling/releases/tag/v2.159.0)
shipped on December 14 with [extraction service models](https://github.com/docling-project/docling/pull/4218)
that separate raw results and validation. Pagebound applies that distinction
locally by retaining box evidence and reason codes outside the staged CSV.
No Docling service or model upgrade is involved.

Next, use validation cases to study split labels and run a separate ablation
on a newly frozen slice to isolate confidence, geometry and payment checks.
Do not retune on these 32 receipts.
