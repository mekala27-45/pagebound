# Validate layout geometry before retrieval

Document reviewers need evidence boxes that refer to a known coordinate frame.
At baseline c7655286f1b01af6cf17a58ecb49981243f57f40, an absent or unknown origin
was silently treated as top-left, and even NOTBOTTOMLEFT matched the bottom-left
suffix test. Missing coordinates silently discarded a region; booleans could
become coordinates. Other malformed inputs leaked TypeError or AttributeError.

The adapter now accepts only the exported TOPLEFT and BOTTOMLEFT origins,
requires finite numeric coordinates (not booleans), rejects missing or malformed
boxes, and validates the transformed polygon against the raster before assigning
an evidence identity. It does not clip or silently repair unsupported geometry.
Validation applies only to the selected page, preserving page isolation.

Acceptance: malformed selected-page boxes raise ContractError, valid digital and
scan cases remain supported, and the retained learned-output demo still works.
The seven-method new regression suite initially recorded 17 failing subtests and
8 errors. After the fix, all 54 dependency-free contracts and both end-to-end
replay tests passed on Python 3.12.16. Exact retained probe verification and
`git diff --check` passed. Claim rendering still reports zero of 18 completion
requirements verified. No raw probe, annotation, model lock or evaluation plan
was changed. These are correctness checks, not model accuracy measurements.

Reproduce:

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/demo_layout_review.py --query "SYN-PROBE pressure"
```

## Research and limits

A Google search on December 6 returned mostly older geometry discussions.
The official [Docling v2.156.0 release](https://github.com/docling-project/docling/releases/tag/v2.156.0),
published December 2, remains within this run's seven-day window and includes
backend adaptations to docling-core serializer improvements. This is continuing
compatibility research from the prior run, not a new announcement today.
Our engineering inference: coordinate metadata is an explicit adapter contract;
unknown serialized origins should fail closed instead of silently moving evidence.
No dependency upgrade or claim of supporting the new VLM/crop path is made.

Remaining work: explicitly map crop origins and test multi-page cropped exports.
The current change rejects malformed geometry; it does not implement crop mapping
or semantic evidence grading. No fresh model inference, paid compute or local
persistence tests were run. Prior CI used zero billable milliseconds; remaining
account and ChatGPT quotas are not exposed, so this run stayed small.

Implementation and regression tests prepared with AI assistance.
