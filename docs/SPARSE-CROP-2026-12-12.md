# Explicit sparse-text OCR for source-bound crops

## Problem and acceptance

The December 11 comparison supported trying sparse-text segmentation on ruled
synthetic tables, but the crop review command hard-coded PSM 6. Its previous
`--help` exposed no segmentation choice. This increment adds `--psm 11` while
keeping PSM 6 as the default. Direct API calls reject noninteger, boolean and
unsupported settings before engine lookup or writes. CLI choices are 6 and 11.

Acceptance: the chosen setting must reach Tesseract and the receipt; coordinate
mapping must remain crop-relative to source-page translation; raw evidence must
remain separate and old comparisons must reproduce unchanged. No automatic
fallback, parameter search or change to the frozen evaluation protocol.

## Reproduce

```sh
python scripts/probe_crop_ocr.py --psm 11 --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/sparse-table
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
```

Use an existing local Tesseract installation and a fresh output directory.
Nothing is downloaded. The receipt records the actual executable and English
model hashes. Each invocation uses one CPU thread and a 30-second OCR timeout.

## Observed outcome

The assistant ran one fresh local Tesseract 5.5.0 invocation on December 12.
It returned `Equipment Pressure kPa SYN-PROBE 12 SYN-CHECK 7`. The exact crop
and traineddata hashes match the earlier December 9 mode-6 receipt, which had
zero words. The crop is 694 by 246 pixels, at source bounds [37, 97, 731, 343]
inside a 768 by 480 pixel page. All seven word polygons replay from raw TSV and
fall inside that page after offset mapping. This verifies coordinate arithmetic
and bounds, not independent visual box accuracy or semantic support.

[Retained receipt, TSV, stderr, manifest and review report](../artifacts/crop-ocr/2026-12-12/sparse-table/)
provide the integration evidence. This is a previously observed synthetic crop,
not an additional held-out trial or independent accuracy estimate. Earlier
negative results and the four-case frozen comparison remain unchanged.

Local Python 3.12.16 checks: 83 contract tests and nine demo tests passed.
Four new tests cover invalid settings before side effects, default/explicit
engine arguments and receipts, CLI rejection, and retained source-page mapping.
Mock command tests are distinct from the single real model invocation. Probe
verification and claim rendering passed; zero of 18 release requirements remain
completed. Local database integration was not run; CI has a separate lane.

## Research, limits and next task

Google search was performed and the primary release feed rechecked. Docling
[v2.158.0](https://github.com/docling-project/docling/releases/tag/v2.158.0),
published December 10 at 16:23:53 UTC, remains the latest verified release. Its
explicit missing-OCR-engine diagnostics are useful context for exposing engine
choices instead of silently selecting fallbacks. This is the same release
reviewed yesterday, not a newly discovered launch or a Docling upgrade here.
The concrete project gap addressed today is the hard-coded crop OCR setting.

Next: freeze a small authorized public-document set and independent labels
before comparing these two modes beyond synthetic development examples. Keep
the default unchanged until that evidence exists. No deployment or benchmark
completion is claimed.

No paid resources or downloads were used. Exact remaining ChatGPT/Actions quota
is unavailable. The prior CI timing endpoint reports 41 seconds and zero billable
milliseconds, not remaining account allowance. The December 12 Duet handoff
restriction was respected: no duplicate Claude messages or external review posts.
Keptcurrent #19 remains open at d43d699 with Linux/Windows parity green; this does
not establish merge, deployment or restored monitoring. Tenthdigit run
48906291607 succeeded; CausalML #1104 remains open.

Prepared with AI assistance; synthetic input and model execution are labeled.
