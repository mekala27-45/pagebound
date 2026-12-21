# Synthetic receipt review replay

A proposal is not an approved total. Reviewers need the source evidence as well as the proposed number. This replay checks whether the local audit workflow retains the relevant pixels on a small, fixed set of fictional receipts. It does not change the receipt policy or auto-acceptance rules.

## Design

Ten receipts were authored and frozen before OCR, independently of the archived CORD and SROIE evaluation inputs. Eight have a designated total and two have unknown or ambiguous references. The fixture is bound by SHA-256 in `evaluator/receipt_review/review_batch.py`. No real receipt images or prior holdout labels are used.

All three columns below use the same generated inputs:

- Full-image oracle: the fixture's annotated total, representing an ideal transcription from all visible information, not a measured manual reviewer.
- Current review desk: one fresh Tesseract pass plus existing bounded row retries. These are proposals only.
- Crop-constrained oracle: approve or correct using the fixture reference only when all annotated reference rows fit inside the retained crops. Otherwise reject for further review. For an unknown reference, reject regardless of the proposal. These scripted actions exercise the existing SQLite record, identical retry and audit export. Gold is never passed to OCR.

The geometry check uses the rendering font's bounding boxes for each annotated row. It measures spatial coverage, not legibility or whether a person could identify the correct total. The oracle has information a reviewer would not have. The replay is a development diagnostic, not a held-out estimate of accuracy or a human study.

## Observed results

Fresh Tesseract 5.5.0, Pillow 13.0.0, Python 3.12, single-thread OCR, English model and the existing OCR plan at base `e69ceef2`. The font, fixture, replay code, model, engine, each source and each audit identity are recorded in the [machine-readable result](../artifacts/receipt-review/2026-12-21-synthetic-review-batch.json).

| Outcome | Full-image oracle | Current proposal | Crop-constrained exported result |
|---|---:|---:|---:|
| Exact (8 known) | 8 | 5 | 6 |
| Wrong (8 known) | 0 | 1 | 0 |
| Missing or unresolved (8 known) | 0 | 2 | 2 |
| Unknown reference with no amount (2 unknown) | 2 | 2 | 2 |
| Unknown reference with an amount (2 unknown) | 0 | 0 | 0 |

Six of eight annotated totals fit completely in the retained crops. Every receipt underwent a scripted review: five approvals, one correction, four rejections. All ten identical retries and subsequent exports preserved the exact recorded decision.

The wrong proposal was `later_amount_due`: the first pass proposed 1400 cents from TOTAL, but the designated AMOUNT DUE row showed 1600 cents and fell outside the retained crop. The crop oracle rejected it. It could only do so because it knows the fixture reference and bounds. A real reviewer looking only at the crop could approve the wrong number.

The `stacked` receipt had its label and price on separate rows. The first-pass/row-retry pipeline remained unresolved, and the retained crops did not cover both annotated rows. The `alternative_label` receipt had no recognized total label, so the full-image fallback retained the amount due; the scripted operator supplied 5670 cents.

Paired transitions were five exact-to-exact, one missing-to-exact, one wrong-to-missing, one missing-to-missing and two unknown-abstained-to-unknown-abstained. These outcomes do not establish safer acceptance in real use.

The median wall time for preparing each receipt was approximately 0.219 s; record, identical retry and export together took approximately 0.0012 s. These are script timings on one cloud environment, not human review times or production latency.

## Reproduce

Use the existing Python, Pillow and Tesseract environment. The fixture requires the exact DejaVu Sans Mono font identified in the replay source. No dependencies are downloaded by the script.

```sh
PYTHONPATH=src python -m evaluator.receipt_review.review_batch /tmp/pagebound-fictional-review
PYTHONPATH=src python -m unittest discover -s tests/unit -p test_receipt_review_batch.py -v
```

The output directory must not exist. It contains generated images, crops, HTML, a SQLite ledger, a summary and separate script timings. Keep it out of the repository. Use the recorded environment hashes to compare exact replays; other OCR builds may differ. Only the numeric synthetic results and digests are committed.

Next: make full-image context easy to access before accepting a proposal, then test with a newly frozen set of receipts and independent reviewers. Keep source identity and record immutability checks. Do not tune the existing holdouts from these results.
