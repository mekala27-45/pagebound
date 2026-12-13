# Public OCR pilot, December 13, 2026

A reviewer copying prices needs the right row, period and punctuation.
The existing comparison accepts only four authored synthetic fixtures.
This separate pilot tests transcription in fixed reading order on a real report.
It cannot establish generalization, choose a default, or assess table semantics.

## Inputs frozen before OCR

Use the [February 24, 2017 USDA Livestock, Poultry & Grain Market News report](https://github.com/jsvine/pdfplumber/blob/af4c1b149d736e876197c345a6b0378d17b3d189/examples/pdfs/ag-energy-round-up-2017-02-24.pdf)
from the pdfplumber example archive. Keep the source PDF and images local.
Use only the report heading and factual table entries, excluding charts, links
and contact details. This convenience sample is outside the NIST/NASA plan.
No change to benchmark admissions, synthetic evidence or held-out cases.

The assistant inspected the rendered page and checked each reference against
PDFium's bounded native text before any recognition. These are OCR-independent
references from one born-digital page, without an independent human annotator.
The four disjoint boxes in [plan.json](plan.json) use half-open pixel coordinates
from the upper left at 144 dpi. Read left to right, top to bottom. Keep the
hyphen in Round-Up, spaced range separators, both unq markers and decimal zeros.
The two ethanol rows contain the current week, prior week and prior year.
The last block contains three biomass rows.

[Docling v2.158.0](https://github.com/docling-project/docling/releases/tag/v2.158.0)
shipped December 10 with a [line-break hyphen fix](https://github.com/docling-project/docling/pull/5593).
This motivates preserving meaningful punctuation. Our single-line heading
tests punctuation retention only. It does not exercise Docling's line joining.

## Decision rule

Pin plan SHA-256 83cc198093052635abf715ce786c04e6e2bfffc8eeb1622cbab0b45053c22c16.
Verify the source, raster, PNGs, parser, scorer, engine and model before inference.
Use PDFium 153.0.7999.0 via pypdfium2 5.13.0, Pillow 13.0.0, RGB PNG level 0.
For each case in order run English Tesseract OEM 1, PSM 6 then 11, once each,
one thread and a 30 second timeout per call. No preprocessing, retries,
reordering, prompt tuning or switching modes per case.

Retain raw TSV, stderr and status. Use level-5 words in engine order.
Apply the existing NFC and whitespace scorer with case and punctuation intact.
Report total word edits divided by total reference tokens for each mode,
exact crops and all predictions. Successful empty output counts as deletions.
Failed or timed-out calls suppress that mode's aggregate. Reject incomplete,
reordered, duplicate or corrupted evidence. Describe differences only.
No promotion or production deployment follows from this pilot.
