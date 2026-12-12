# Fixed synthetic OCR segmentation comparison

## Problem and acceptance

Document reviewers can miss a negative sign or unit when OCR returns plausible
text. The December 9 table yielded no words, while its heading worked. That
observed pair remains a development diagnostic. This separate comparison asks
whether Tesseract's sparse-text mode (PSM 11) reduces text errors relative to its
uniform-block mode (PSM 6) on four newly authored images. This is a small synthetic
smoke comparison, not a representative document benchmark or evidence of demand.

Before any OCR on these images, commit this protocol, the exact PNGs, labels,
renderer and execution/scoring code to the existing draft. Keep that commit as
the pre-inference record. Do not alter cases, labels, preprocessing, modes or
metrics after observing output. Future changes require a new comparison.

Acceptance: run all eight planned case/mode pairs exactly once, retain raw TSV
and stderr for each, verify source/plan/model identity, score successful empty
recognition as deletions, and expose failed or timed-out trials. Missing trials
must prevent a complete report. Do not select a winner from successful trials
only. Preserve all earlier model evidence and held-out protocols.

## Frozen design

Four inputs: pressure and temperature headings, plus ruled tables with the same
values. References follow the author's row-major order. Negative signs, units,
case and punctuation matter. `evaluator/ocr_comparison/plan.json` contains the
exact labels and image hashes. The pinned font renderer makes new images with
Pillow 13.0.0; inference uses the committed PNG bytes and needs no renderer.

Baseline PSM 6; sole alternative PSM 11. English, OEM 1, Tesseract 5.5.0, pinned
executable and traineddata hashes, one CPU thread, 30 seconds per trial. Case
order then mode order are fixed. No threshold search, retries or optional engine
fallback. Eight small CPU calls maximum. No model downloads, API calls or costs.
The labels live in the evaluator and are never sent to Tesseract or runtime code.

Primary outcome: per-mode micro word error rate (sum of edits / reference words).
Secondary: exact-match case count and per-case word errors. NFC and whitespace
splitting only. No punctuation/sign normalization; no WER clipping. Tables are
scored as text order, not structure. Failed/timeout rows are retained with no
text score and make that mode's overall WER unavailable. A successful empty TSV
has zero words and counts all reference words as deletions. Raw TSV without the
required schema is invalid evidence. No confidence interval from four cases.

## Reproduction

Use the plan SHA recorded in the result note or compute it from the pre-inference
commit. `run` requires the pinned existing local executable and English model;
it refuses an existing output directory. `score` uses only standard Python.

```sh
python evaluator/ocr_comparison/compare.py run --plan-sha256 PLAN_SHA --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/ocr-comparison
python evaluator/ocr_comparison/compare.py score --plan-sha256 PLAN_SHA --output outputs/ocr-comparison
```

A different platform can replay scores without installing Tesseract. A fresh
inference reproduction requires the pinned environment; mismatched hashes fail
explicitly instead of quietly switching engines. Contract tests use mocked
process outcomes and must not be presented as model measurements.

## Recent context

Google discovery was followed by primary release verification. Docling
[v2.158.0](https://github.com/docling-project/docling/releases/tag/v2.158.0),
published December 10, 2026 at 16:23:53 UTC, adds explicit diagnostics when auto
OCR finds no engine and reports VLM repetition stops as partial success. These
are separate changes, not a claim that this experiment upgrades Docling. The
engineering lesson applied here is to distinguish absent/failed execution from
valid but empty recognition rather than silently excluding either.

Prepared with AI assistance. Inputs are authored synthetic data, not customer
documents. Prior annotations, original 18-trial protocol and failures are unchanged.
