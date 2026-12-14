# Receipt total review pilot, December 14, 2026

A bookkeeper copying totals can accidentally enter cash tendered or a subtotal.
Test whether geometry and payment reconciliation reduce incorrect accepted
totals at the cost of more manual review. Only stage a local CSV for inspection.
There is no ledger integration. This study is separate from the USDA pilot
and Pagebound release requirements.

## Frozen inputs

[CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2/tree/7f0115a4b758a71d6473b8d085751692da2fef98),
Park et al., [CORD](https://github.com/clovaai/cord), 2019,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Use [Palakshchat15's archive](https://github.com/Palakshchat15/doc-ai-receipts/tree/91300ba8a852cb0c2d10407abcbe39c9f2632bd3/data)
of RapidOCR boxes and normalized labels derived from that dataset. Credit the
archive author for inference, split manifests and label conversion. Pagebound
adds selection, parsing, reconciliation and scoring. No source images or personal
receipt contents are included in this repo. Git blob identities are in run.py.

Use all 100 validation records for development. Freeze the policy before opening
test files. Evaluate the first 32 lexicographically sorted test IDs once, paired
across arms. Never substitute rows. Use only OCR boxes and image dimensions
for decisions. Do not consult reference totals until after staging.

## Acceptance and measures

* Both arms require one recognized standalone total label. Baseline takes the
  next OCR box if it parses as positive whole rupiah. Allow comma or period
  thousands grouping, optional Rp prefix, no decimal fractions or signs.
* Guarded requires one right-hand box overlapping at least half the shorter
  height. Both scores must be at least 0.90. If reading order disagrees,
  require independent same-row cash minus change to confirm the spatial price.
  Readable conflicting payment arithmetic vetoes acceptance. Keep the original
  text and pixel quadrilaterals for inspection. Leave ambiguous rows out of CSV.
* Report exact accepted and incorrect accepted counts against the archive's
  normalized totals, unverified accepts separately for missing labels, review
  fraction over all receipts, and fallback accepts. Review counts as no exact
  extraction. Never drop a failed case or report missing labels as correct.
* Alternate order by ID position. Time one call per policy and receipt with
  process_time_ns, reporting median decision CPU only. Exclude prior OCR,
  downloads, JSON parsing, scoring and disk writes. No latency claims beyond
  this run. No tuning or promotion on this small, nonrandom test slice.

The existing USDA modes, raw evidence and default remain unchanged.
