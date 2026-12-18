# Can grouping words recover receipt totals?

The existing same-row rule needs exactly one box to the right of a label.
It misses `TOTAL PAYABLE : RM 12.30` when each word is a separate box.
It can also read `SUB TOTAL 19.00` as the total if SUB is on the left.

The experimental parser keeps the unique-label check. It orders all boxes
with at least half the shorter height overlapping the label, rejects
horizontal overlaps, and checks the entire row against the existing label
list and price format. A separate RM can precede the price. The parser
runs in the evaluator only.

## Development comparison

Both rules saw the same 626 SROIE training receipts in each condition.
The simulation splits annotations on whitespace into equal-width slices
and leaves boxes too narrow for one pixel per word intact. It does not
model OCR misrecognition, drift or realistic word widths.

| Input | Rule | Exact | Wrong | Missing |
|---|---|---:|---:|---:|
| Annotated boxes | Same row | 178 | 4 | 444 |
| Annotated boxes | Grouped | 189 | 7 | 430 |
| Simulated word boxes | Same row | 25 | 0 | 601 |
| Simulated word boxes | Grouped | 27 | 0 | 599 |

Both rules abstained on all 35 unparseable references in both conditions.
Those receipts count as missing. No candidate had an unknown reference.

On annotated boxes, grouping recovered 20 exact totals, lost nine and
added three wrong proposals. All four earlier wrong proposals remained.
The three new errors shared a GRAND TOTAL label and a separate colon.

| Training key | Grouped amount | Reference |
|---|---:|---:|
| X51005719917 | 33.00 | 60.60 |
| X51006414675 | 12.40 | 21.60 |
| X51006414674 | 3.90 | 25.60 |

On simulated words, grouping recovered seven exact totals and lost five.
Only 27 receipts produced candidates. Keep the current review policy.
Inspect the vertical alignment of neighboring payment and change rows on
development data before considering any new evaluation. No test split,
OCR inference, payment reconciliation or export change was involved.

## Replay with Python 3.12

```sh
python -m evaluator.receipt_review.word_groups --fetch > groups.json
diff -u artifacts/receipt-review/2026-12-18-groups.json groups.json
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_word_groups.py'
```

Omit `--fetch` with the pinned training file in `outputs/sroie/train.jsonl`.
[Paired counts](../artifacts/receipt-review/2026-12-18-groups.json)
include its digest. Huang et al., ICDAR 2019 SROIE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
via the [jsdnrs conversion](https://github.com/jsdnrs/ICDAR2019-SROIE/tree/77c4c11490e3c4179ee22f86611569c71c04b5f9).
