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

## Reproduce the receipt examples

The implementation is in [draft PR #1](https://github.com/mekala27-45/pagebound/pull/1). Use Python 3.12 and the revision below. The two test files run offline with the standard library.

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
