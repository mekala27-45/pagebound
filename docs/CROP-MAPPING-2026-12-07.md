# Bind crop-local extraction to the original page

## Problem and acceptance

A reviewer may convert only a region of a long document. Its extracted boxes
start at the crop origin, while the evidence overlay belongs to the full page.
At baseline ee63c3a9482f168bdeee93b4d56024f218257d8b, Pagebound had no explicit
crop frame. Reusing the full-page transform would lose the crop offset.

Acceptance: explicit crop dimensions and raster bounds map boxes back to the
original page, with correct TOPLEFT/BOTTOMLEFT conversion, nonuniform resizing,
and page selection. Reject boxes outside the crop even when their mapped points
fit the full raster. Preserve existing full-page rows and IDs when omitted.
Bind the crop frame to region identity without mutating input metadata.

## Implementation

`normalize_document(..., crop_frame=...)` accepts converter width/height and
axis-aligned raster bounds. It validates the frame before processing any rows,
validates local boxes, applies scale and translation, and validates the final
polygon. Separately converted crops explicitly use `converted_page_number=1`
while retaining their original source page. The default full-page path is unchanged.

For example, a 50-by-50 converter frame bound to raster pixels [60,80,160,180]
maps local [10,20,30,40] to [80,120,120,160]. Both axes scale by two, then add
the full-page offset. Bottom-left coordinates first invert using the crop's
height, not the full page's height.

The opt-in frame is for crop-local boxes only. Table cell `raw_bbox` values
remain raw exported coordinates; they are not independently mapped overlays.
The crop must be an axis-aligned resize without added canvas padding, rotation
or perspective. Callers remain responsible for supplying the actual frame;
geometry validity does not establish semantic support or authenticity.

## Validation

Seven new regression methods recorded 45 errors against the baseline because
`crop_frame` was unsupported. With the implementation, 61 dependency-free
contracts and three demo tests passed on Python 3.12.16. A comparison against
the previous adapter confirmed identical full-page normalized rows and IDs for
the retained Docling probe. Probe receipt verification passed; claim rendering
still reports zero of 18 completion requirements verified.

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
python scripts/demo_crop_mapping.py
```

The new command prints two separately converted page-1 crops mapped to their
distinct original source pages. This is an authored coordinate simulation with
synthetic metadata, zero benchmark trials and no admission-ready evidence.
The existing learned-output replay demo also remains tested. No fresh model
execution, annotation, raw receipt, model lock or preregistered plan changed.
No local database integration test was run; the existing CI job covers that lane.

## Research and limits

A Google search on December 7 surfaced Docling's recent VLM/crop work. The
primary [v2.156.0 release](https://github.com/docling-project/docling/releases/tag/v2.156.0)
was published December 2 at 10:11:54 UTC, within this run's seven-day window.
It changes the default VLM preset to Granite Docling V2 500M and adapts backends
to serializer changes. This continues the previous run's compatibility research,
not a new announcement today; Pagebound's model lock remains unchanged.

The related [crop pipeline PR #5612](https://github.com/docling-project/docling/pull/5612)
merged November 30, older context at this run's time. Its actual source says the
layout model owns page geometry and the VLM fills in content. Therefore already
assembled Docling output must use the normal full-page path. The new opt-in
mapping supports separately converted crops; it does not claim integration with
or accuracy for that new experimental pipeline. This distinction avoids applying
an offset twice.

Next: create a receipt-bound cropped PDF fixture and verify real converter output
against its original raster before adding a cropped inference lane. Keep padded
canvas transforms and model evaluation separate from the current geometry checks.

Prior CI run 47660980957 reported zero billable milliseconds. Remaining account
and ChatGPT allowance are not exposed. This increment used local checks and no
new model download, paid service or compute sweep.

Implementation and regression tests prepared with AI assistance.
