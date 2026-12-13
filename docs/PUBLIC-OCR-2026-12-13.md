# One public page changes the picture

The synthetic comparison favored sparse OCR. Does it still help a reviewer
copying a real price table? The earlier runner accepts only four synthetic
images. This isolated pilot adds four source-checked crops, paired inference
and an offline replay without changing that runner or the product default.

[Pre-inference protocol](../evaluator/public_ocr/PROTOCOL.md) ·
[Source, boxes and labels](../evaluator/public_ocr/plan.json) ·
[Eight raw calls](../artifacts/public-ocr/2026-12-13.json)

| Crop | Reference words | Mode 6 edits | Mode 11 edits |
| --- | ---: | ---: | ---: |
| Report heading | 5 | 0 | 0 |
| Iowa ethanol | 10 | 4 | 6 |
| Wisconsin ethanol | 6 | 2 | 3 |
| Biomass block | 12 | 0 | 0 |
| Total | 33 | 6 (18.2%) | 9 (27.3%) |

Both modes copied the title and three biomass rows exactly. On Iowa, both
preserved the numbers. Joining a separator to a price changed two tokens
(`1.35 -`) to one (`1.35-`), costing two edits. On Wisconsin, mode 6 read
both `unq` markers as `ung`. Mode 11 recovered one but split the state name.
A word error rate alone cannot tell a reviewer which prices need correction.

These are four related regions on one born-digital report. References were
checked against the page image and native PDF text by the assistant. There
was no independent human labeling. No estimates for scanned documents, box
accuracy, downstream answer correctness or the frozen release evaluation.
Keep mode 6 as the default. Next, separately specify a field-level check for
range endpoints and missing-value markers before testing another document.

## Reproduce

The assistant ran eight local CPU calls with Tesseract 5.5.0. All returned
zero exit codes. Python 3.12.16 passed 89 contract tests, nine demo tests,
probe verification and claim rendering. Local database integration was not run.

```sh
python -m evaluator.public_ocr.pilot
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
```

Replay needs only the standard library. It checks the frozen plan, scoring
code, runner, trial order, image bindings and raw bytes. The contract suite
pins the entire retained receipt. To repeat inference, use the exact builds
in the protocol and save the PDF from the plan's source URL locally. Then run

```sh
python -m evaluator.public_ocr.pilot --run ag-energy-round-up-2017-02-24.pdf /usr/share/tesseract-ocr/5/tessdata outputs/new-pilot.json
```

Use a new output path. Different fonts or builds can change raster bytes.
The command refuses mismatched inputs before inference. The receipt embeds
lossless base64 TSV and stderr. A null return code denotes a timeout.
