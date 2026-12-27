# Does OCR help a reviewer catch a wrong total?

A receipt can show a total before a fee or discount. The question for a bookkeeper is how much was finally billed. A plausible suggestion can help with transcription or anchor a reviewer on the wrong line.

This is a development exercise on 12 new fictional receipts. The [earlier replay](RECEIPT-REVIEW-BATCH-2026-12-21.md) used scripted decisions with access to the answer key. Here each reviewer gets only the image, sometimes with OCR assistance. Reviewers can accept a suggestion, enter their own total or mark the receipt unverifiable. No action updates a ledger or changes the approval policy.

## Prepare the exercise

Use Python 3.12 with Pillow 13.0.0, DejaVu Sans Mono, Tesseract 5 and English tessdata. The default paths match Debian. Use `build --help` for the model and font options. Run from the repository root with a new output directory.

```sh
PYTHONPATH=src python -m evaluator.receipt_review.trial build outputs/trial
```

The command renders the frozen fixture and runs the existing OCR queue once per receipt, including bounded row retries. Keep the output directory private and unchanged. Distribute only the standalone HTML forms, one per reviewer. The organizer's directory and this repository contain the answer key.

- Give form A and form B to different reviewers who have not seen these cases. Randomly assign which person starts with assistance. Do not ask one person to complete both.
- Each person sees every image once, in the same order. A starts with the image alone and B starts with the OCR view. The views alternate, so each person gets six of each and each receipt has one decision in each condition.
- Both views show the original. The assisted view adds retained crops and a suggestion when available. Only an explicit choice advances the form. Each reviewer downloads a JSON file at completion.
- Use a clean browser profile for each participant. Reloading restores completed decisions when browser storage is available. If storage is unavailable, complete the form in one tab. A reload restarts the unfinished item's timer. Record interruptions separately and exclude interrupted sessions from timing comparisons.

## Score two returned forms

```sh
PYTHONPATH=src python -m evaluator.receipt_review.trial score outputs/trial review-A.json review-B.json > paired.json
```

The default is a scripted check with no timing claims. Add `--operator` only for two actual independent reviewers. Visible milliseconds include reading and entry, exclude hidden-tab time and can include idle time. These are self-reported browser measurements. They cannot verify who answered or establish a causal effect.

The grader rechecks evidence and binds ordered answers to their form, fixture, source, OCR plan, crops and trial code. Reusing the same exports gives the same report. Keep the same checkout and original output directory. Edited images, missing answers, relabeled arms or mismatched tokens fail validation. The tokens detect accidental mixing of exports. They do not authenticate participants.

Read wrong accepted totals alongside rejections. A view that rejects every hard case can look safe while leaving the workload unchanged. Unknown references stay separate. A replacement can correct a proposal or spoil a correct one. The report separates these changes from filling a missing proposal and shows paired transitions by receipt. The two forms balance exposure, but effects of individual reviewers and the particular cases remain.

## Inspect the decisions offline

After building the trial, generate a private organizer report. It contains the answer key, original images and evidence crops. Keep it away from participants until both forms have been returned.

```sh
PYTHONPATH=src python -m evaluator.receipt_review.trial_report outputs/trial outputs/trial/example.html --example
PYTHONPATH=src python -m evaluator.receipt_review.trial_report outputs/trial outputs/trial/report.html --exports review-A.json review-B.json
```

Open the new HTML file in a browser. Select a tile or filter to wrong assisted totals. Compare the receipt with the retained crop, then check the reference. Each column represents one receipt. No OCR rerun is needed. Export order does not matter. The report refuses to replace an existing file.

The example uses fixed fictional decisions. Each view has seven correct entries, but they differ on four known cases. Receipt 02 illustrates a delivery fee. Receipt 09 shows an overlooked voucher. These are scripted examples of disagreement, with no measured reviewer benefit.

The original JSON field `filled_missing` counts **all** assisted entries without a proposal. It includes guesses on receipts with no verified reference. The report splits that count into exact, wrong and unverified entries. The command also prints the summary as JSON. Only use `--operator` with two real independent exports. It is disabled for the example.

## Frozen queue baseline

The [fixture](../evaluator/receipt_review/trial.json) and review protocol were fixed before the first run. The [retained results](../artifacts/receipt-review/2026-12-26-trial.json) contain the source and evidence digests, OCR settings, proposals and references. No images or operator decisions are published. This run used Tesseract 5.5.0 on the December 26 fixture. Other builds and language data may change the proposals.

| Reference | Exact proposal | Wrong proposal | No proposal |
| --- | ---: | ---: | ---: |
| Known (10) | 4 | 2 | 4 |
| Unknown (2) | n/a | n/a | 2 |

Both wrong proposals selected a total above a later amount due, once before a delivery charge and once before a voucher. Keeping the entire source beside the crop makes both lines available. Whether people catch these errors remains unmeasured. The synthetic cases are separate from CORD and SROIE. No tuning, human speedup or production accuracy claim is based on them.

## Checks

```sh
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_receipt_trial*.py'
python -m unittest discover -s tests/demo -p 'test_receipt_trial_browser.py'
```

The browser tests use a synthetic image and controlled suggestions to check both the forms and the organizer report. It requires a working Chrome or Chromium installation. The unit tests need neither a browser nor Tesseract.
