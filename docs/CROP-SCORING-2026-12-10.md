# Reproducible scoring of the retained OCR probe

## Problem and acceptance

Baseline 9452e854657c4073e10fcb5231705512db22e559 retained two local OCR
outcomes but had no executable text-error comparison. Word counts alone cannot
distinguish correct text from substitutions. The new evaluator computes token
Levenshtein distance and exact match using reference strings from the original
PDF authoring script, independently of the OCR text. It does not claim independent
human annotation: the two outcomes were already observed before these labels
were recorded. This is retrospective diagnostic scoring, not preregistration.

Acceptance: include empty recognition results, preserve signs/case/punctuation,
verify raw output and receipt identity, and reproduce the same scores without
model execution. Missing or modified evidence must fail rather than disappear
from the denominator. Runtime code cannot access these evaluator references.

## Results

| Case | Reference words | Word edits | Word error rate | Exact match |
| --- | ---: | ---: | ---: | --- |
| Table | 7 | 7 | 1.0 | No |
| Heading | 2 | 0 | 0.0 | Yes |

Micro word error rate is 7/9, approximately 0.778. It is not the unweighted mean
of the two case rates. The table's empty OCR output counts as seven deletions.
Insertions can produce rates above one; the scorer does not clamp them. NFC and
whitespace tokenization are the only normalization. These are two synthetic
smoke cases, zero benchmark trials, with no confidence interval or generalization
claim. Table reference order follows the row-major authoring strings; this scorer
does not measure table structure or spatial correctness.

The committed [score](../artifacts/crop-ocr/2026-12-10/score.json) includes scorer
and reference digests and the pinned receipt digests. Before scoring, the evaluator
checks the authoring script, receipt, TSV, stderr and crop-manifest hashes, and
checks that TSV words agree with receipt words. Existing evidence is untouched.

```sh
python evaluator/crop_ocr.py
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
```

Python 3.12.16 local validation: 71 contract tests and nine demo tests passed.
Six new test methods cover edit operations, empty predictions, Unicode,
punctuation/sign retention, micro aggregation, repeatability and altered/missing
evidence. No fresh OCR, parameter sweep or new model download was needed.
Original held-out protocols, model locks and negative findings remain unchanged.

## Research and next step

Connected Google access failed because browser.js was unavailable. Primary
GitHub release verification found [Inspect AI 0.3.297](https://github.com/UKGovernmentBEIS/inspect_ai/releases/tag/0.3.297),
published December 9 at 20:55:17 UTC, including reproducible bootstrap seeding and
rescoring fixes. Our engineering inference is that replayed evaluation needs
explicit metric definitions and evidence identity. This change implements that
small gap in Pagebound; it does not add Inspect AI or claim bootstrap uncertainty
from two examples.

Next: freeze a new, separately authored table/heading comparison and its reference
labels before running alternative OCR segmentation settings. Today's cases are
already observed and must remain development diagnostics. No spending occurred;
remaining ChatGPT/account quota is not exposed. Previous CI recorded 39 seconds
and zero billable milliseconds. No local database integration test ran.

Implementation and tests prepared with AI assistance.
