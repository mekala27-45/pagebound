# Review a receipt when OCR order and position disagree

A bookkeeper checking a flagged total needs to see which number follows the
label in OCR order and which number sits beside it on the page. The original
pilot exposes raw box evidence across JSON records. This view pairs the two
readings and groups receipts by the reason for review.

## Run locally with Python 3.12

```sh
python -m evaluator.receipt_review.queue outputs/review --fetch
diff artifacts/receipt-review/2026-12-16-dev.json outputs/review/summary.json
PYTHONPATH=src python -m unittest discover -s tests/unit -p 'test_receipt*.py'
```

Use an unused output directory. Omit `--fetch` when the two pinned development
files are in `outputs/cord`. The [archive and license](../evaluator/receipt_review/PROTOCOL.md)
cover Park et al.'s CORD v2 and Palakshchat15's archived RapidOCR predictions
and normalized labels. No inference service or fresh OCR is involved.

Open `outputs/review/index.html` offline. Find `validation_097`. The total label
is box 4. The next box (5) reads 30,000 IDR lower down. Box 3 on the same row
reads 25,000 IDR. Both scores round to 1.000. Use the original receipt to
verify a transaction. The view includes only candidate values, positions,
scores and review reasons. It has no approval or export action.

The CLI writes the queue and HTML before scoring. Inspect the original pixel
quadrilaterals in `queue.json`. An unreadable or additional right-hand token
can block a unique candidate. Receipts with missing or duplicate total labels
stay in the queue for inspection. Only aggregate results enter the repository.

## Development observations

Codex ran two identical offline replays on the 100 development receipts.
All 47 referrals from the frozen guard appeared exactly once. The
[summary](../artifacts/receipt-review/2026-12-16-dev.json) counts candidates
for analysis only. Two unlabeled receipts lacked a recognized total and are
excluded from correctness counts.

| Reason | Reviews | What the evidence shows |
| --- | ---: | --- |
| Unclear total row | 17 | The next box matched four times and was wrong four times. Nine lacked a positive next amount. |
| No total label | 15 | Includes both unavailable references. |
| Reading order conflict | 11 | The unique right-hand candidate matched all 11 references. The next box matched four, differed once and supplied no positive amount six times. |
| Multiple totals | 2 | No unique label. |
| Payment conflict | 1 | Both candidates matched. Cash and change were not both zero. |
| Low confidence | 1 | Both candidates were wrong. |

A correct amount can occur in multiple boxes. Matching the reference does
not establish localization accuracy. The 11 conflicts suggest where to show
evidence first. No review-time study or new held-out validation was run.
Keep the guard unchanged and test on independent receipts before considering
any automatic acceptance rule. Preserve the [frozen evaluation](RECEIPT-ABLATION-2026-12-15.md).

## Related change

[Docling v2.159.1](https://github.com/docling-project/docling/releases/tag/v2.159.1)
shipped December 16. [PR #4088](https://github.com/docling-project/docling/pull/4088)
aligns TableFormer grid offsets with physical cell geometry to avoid assigning
values to the wrong headers. Pagebound applies the same diagnostic question
to receipts by showing reading order beside geometry. It adds no Docling dependency.
