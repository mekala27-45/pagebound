# pagebound
Document evidence workbench with source-bound geometry, OCR, and independent multimodal evaluation. Build in progress.

Pagebound helps document reviewers locate the source region behind extracted text
and tables. The current local demo searches a retained learned Docling extraction
of an authored synthetic pressure table and returns its page, polygon, table
headers, and exact source/extraction digests. It does not generate an answer or
grade whether the evidence supports a claim.

## Try the local evidence review

Use Python 3.12 on the `codex/pagebound-recovery` draft branch:

```sh
python -m pip install pypdfium2==5.13.0 pillow==13.0.0
python scripts/demo_layout_review.py --query "SYN-PROBE pressure"
python scripts/demo_layout_review.py --query "voltage" --output outputs/no-match
```

The first command writes `outputs/layout-review/review.json` and a source raster
`probe-digital.png`. Its top match is the table containing SYN-PROBE, with six
cells and header ancestry. The second query has no matching evidence and returns
`insufficient_evidence`. Paths are local; nothing is uploaded. The script verifies
the retained model receipts and source hashes before using them.

This is **replay of recorded model output**, not fresh inference. The authored
probe is synthetic, is not held-out data, and contributes zero benchmark trials.
BM25 ranks the extracted regions; relevance scores are not confidence or proof
of correctness. The parser, source mapping and raster creation run locally.
The demo needs no model download, API key, database or hosted service.

## Page mapping contract

`normalize_document(document, render)` accepts only the one-based converted page
matching `render["physical_page_index"] + 1`. For a separately converted page,
explicitly pass `converted_page_number=1`; its original source page identity is
preserved. The mapping is included in region identity. Unknown/malformed page
numbers fail validation. For scans created by `render_packets`, bottom-left
coordinates use the expanded scan PDF height, not the original page height.

## Checks and limitations

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
```

The dependency-free contracts do not require the PDF renderer. The demo checks do.
Fresh model comparison, the independent public-document benchmark, live hosting
and final release remain incomplete. Existing evidence and evaluation plans are
preserved. See [the implementation and validation note](docs/LAYOUT-REVIEW-2026-12-05.md)
and [retained model probe evidence](docs/PROBES.md).

Layout normalization now rejects missing or unknown coordinate origins,
nonfinite or boolean coordinates, and polygons outside their bound raster before
indexing. See the [geometry validation note](docs/LAYOUT-VALIDATION-2026-12-06.md)
for reproduction and remaining crop-mapping limits.
