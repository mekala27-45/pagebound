# When a high-confidence total is wrong

On test_035, RapidOCR read 5,000 with a score of 0.999. The printed
payment fields were read as 104,000 cash and 50,000 change. Their
difference of 54,000 matches the reference. The guard sent the receipt to
review without substituting that amount. On test_099, the opposite tradeoff
appeared. Zero cash and zero change conflicted with a correct 75,000 total.

## Same 68 receipts, three staging decisions

| Policy | Correct staged | Wrong staged | Unknown staged | Manual review |
| --- | ---: | ---: | ---: | ---: |
| Next box | 33 | 1 | 0 | 34 (50.0%) |
| Next box with confidence veto | 33 | 1 | 0 | 34 (50.0%) |
| Full guard | 31 | 0 | 0 | 37 (54.4%) |

All policies referred the four receipts without a normalized reference to
review. The other 64 were labeled. The confidence veto changed no decisions.
Against either simpler policy, the full guard kept 27 correct totals and 30
reviews unchanged. Six correct totals and one wrong total moved to review.
Payment confirmation recovered four correct totals from review. No amount
changed among receipts staged by both policies.

The net cost was three additional reviews and two fewer correct staged totals
for one fewer observed error. The [first 32](RECEIPT-REVIEW-2026-12-14.md)
had a different failure mode. Confidence alone caught that error. Keep the
two slices separate. Neither establishes safety on future receipts.

## Reproduce on Python 3.12

```sh
python -m evaluator.receipt_review.ablation outputs/ablation --fetch
diff -ru artifacts/receipt-review/2026-12-15 outputs/ablation
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_receipt*.py'
```

Use a fresh output directory. Omit `--fetch` with the pinned test JSONL files
in `outputs/cord`. Codex ran this local replay on the remaining test IDs
after [freezing the plan](https://github.com/mekala27-45/pagebound/commit/f4d3893233c4b54ccb06d793872cb709e6558f20).
The original archive had been loaded previously. No new OCR, model training,
ledger writes or policy changes. These are simulated staging decisions.

[Plan](../evaluator/receipt_review/ABLATION.md) ·
[CORD v2 and Palakshchat15 archive attribution](../evaluator/receipt_review/PROTOCOL.md) ·
[All transitions](../artifacts/receipt-review/2026-12-15/summary.json) ·
[Per-receipt outcomes](../artifacts/receipt-review/2026-12-15/paired.csv)

Next, measure how often zero-valued payment fields and conflicting reading
order occur on development data. Reserve fresh data before evaluating any
revised policy.
