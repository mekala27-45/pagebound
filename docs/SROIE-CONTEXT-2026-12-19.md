# When TOTAL belongs to a tax or quantity row

The [grouped parser](SROIE-GROUPS-2026-12-18.md) requires one recognized
label before it reads the row. Whitespace splitting turned 499 of 626
training receipts into multiple-label cases, up from 119 with the original
boxes. In this synthetic example, three rows contain the word TOTAL.

```text
TOTAL GST       RM  1.00
TOTAL QTY              3
TOTAL PAYABLE   RM 19.00
```

The baseline abstains. The experimental parser proposes 19.00. It checks
the entire row around each repeated TOTAL, in horizontal order. It masks
a TOTAL label only on a complete SUB TOTAL, TOTAL GST or TAX TOTAL row
with a two-decimal amount, or a TOTAL QTY or TOTAL QUANTITY row with an
integer count. All boxes stay in place. The original grouping rule then
requires one label and one readable price. Two competing final totals
still block a proposal, even if their amounts agree.

## Training comparison

Both parsers saw the same 626 SROIE training receipts in each condition.
The simulation splits annotated words into equal-width slices. It does
not simulate recognition errors or actual word geometry.

| Input | Parser | Exact | Wrong | Abstain | Unscorable proposals |
|---|---|---:|---:|---:|---:|
| Annotated boxes | Grouped | 189 | 7 | 430 | 0 |
| Annotated boxes | With context | 189 | 7 | 430 | 0 |
| Simulated words | Grouped | 27 | 0 | 599 | 0 |
| Simulated words | With context | 42 | 0 | 584 | 0 |

Only 15 decisions changed, all from abstain to exact on simulated words.
The [paired results](../artifacts/receipt-review/2026-12-19-context.json)
list each changed receipt. Both rules abstained on all 35 receipts with
an unknown reference. They are included in the abstention counts.

The label list came from inspecting this training split. The seven errors
on annotated boxes remain. There is no new holdout or OCR evidence here.
Keep this rule in the evaluator. A next check would use fresh development
OCR that preserves tax and quantity tokens. The archived masked word
stream cannot recover those tokens.

## Reproduce

From the repository root with Python 3.12, run

```sh
python -m evaluator.receipt_review.total_context --fetch > context.json
diff -u artifacts/receipt-review/2026-12-19-context.json context.json
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_total_context.py'
```

Omit `--fetch` with the pinned `outputs/sroie/train.jsonl` in place.
Source data from Huang et al., ICDAR 2019 SROIE,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), via the
[jsdnrs conversion](https://github.com/jsdnrs/ICDAR2019-SROIE/tree/77c4c11490e3c4179ee22f86611569c71c04b5f9).
Codex assisted with the implementation and ran the cached comparison.
