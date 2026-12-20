# Does row context still help after OCR?

Only one of six selected training receipts kept the improvement seen with
simulated word boxes. On X51006554833, Tesseract read three TOTAL labels.
The grouped rule abstained. The context rule recognized the quantity row
and the tax row ending in 1.44, leaving **28.90** as the only final total.
It matched the reference.

| Input on the same six receipts | Exact | Wrong | Abstain | Unknown reference |
|---|---:|---:|---:|---:|
| Simulated words, grouped | 0 | 0 | 6 | 0 |
| Simulated words, context | 6 | 0 | 0 | 0 |
| Tesseract, grouped | 1 | 0 | 5 | 0 |
| Tesseract, context | 2 | 0 | 4 | 0 |

Both rules proposed 52.00 correctly on X51007391372. Both abstained on
four receipts. Three of those had multiple recognized labels. On the
fourth, X51005301667, OCR found a single TOTAL label but no parseable
final price on that row. [Paired decisions and references](../artifacts/receipt-review/2026-12-19-context-ocr.json)
include all six receipts.

## Selection and limits

This is a development diagnostic. We deliberately selected from the 15
[simulated recoveries](SROIE-CONTEXT-2026-12-19.md) in the 626 training
receipts. Before running OCR, we sorted those IDs by SHA-256 of the UTF-8
ID and took the first six. This selection favors the context rule. It
cannot estimate performance on unseen receipts or the cost of false
proposals. The existing holdout, export policy and OCR defaults are unchanged.

## Offline replay

From the project root with Python 3.12, run

```sh
python -m evaluator.receipt_review.context_ocr > replay.json
diff -u artifacts/receipt-review/2026-12-19-context-ocr.json replay.json
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_context_ocr.py'
```

The [masked streams](../artifacts/receipt-review/2026-12-19-context-words.json)
keep word order, geometry, label vocabulary and normalized prices. Bare
integers become 1 to preserve the count check. Other words become ?.
Capture checks that masking preserves both proposed amounts. Replay verifies
the archive, source and plan hashes. The references come from the pinned
training comparison and only enter scoring.

## Capture provenance

Huang et al., ICDAR 2019 SROIE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
via the [jsdnrs conversion](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE/tree/bffe40c26759f3376ec2b3ae9031dbba54cd587c).
These are viewer JPEG derivatives. Original competition image hashes are unknown.
For the train split, follow the [viewer procedure](SROIE-OCR-2026-12-18.md)
using the [six viewer offsets and image hashes](../evaluator/receipt_review/context_ocr.json).
We checked each key, annotation words, boxes, entities and image size against
the pinned training JSONL, plus the viewer revision and decoded dimensions.

With verified local JPEGs named by ID in a clean outputs/context folder,
capture once using the pinned Tesseract 5.5.0 binary and English model,
one thread, page segmentation mode 6 and no preprocessing.

```sh
python -m evaluator.receipt_review.context_ocr --capture outputs/context --streams outputs/context/words.json
cmp outputs/context/words.json artifacts/receipt-review/2026-12-19-context-words.json
```

Codex implemented the diagnostic, ran local OCR once per image and tested
the replay. Images and raw TSV remain outside the repository.
