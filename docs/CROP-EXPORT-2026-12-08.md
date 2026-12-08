# Export inspectable source evidence

At baseline 93ea8a58b66892b17c6dce744a905604d4e2aa33, the local replay demo
wrote a full raster and JSON polygons. Reviewers had no command to save each
matched region as an image with a provenance manifest. Yesterday's crop example
was a coordinate simulation; it did not export real source pixels.

The optional `--export-crops` path now exports actual PNG crops from the verified
probe raster. It hashes the exact bytes it opens, checks every match's raster
and source digests, dimensions and polygon, then writes images and a manifest.
The manifest includes report digest, region/page identity, crop PNG digest,
original polygon and the integer raster bounds with floor/ceil enclosure.
The crop frame can be used for a subsequent crop-local converter operating in
pixel coordinates. Other converter units require explicit dimensions.

Acceptance: exported pixels match the source slice exactly; invalid later
matches leave no partial export; an altered raster is rejected; no-match reports
produce no invented crop; existing exports and their reports remain untouched.
The output directory is newly created and the manifest is written last. A disk
failure may leave files without a manifest; such a directory is incomplete.

Validation on Python 3.12.16: 61 dependency-free contracts and nine demo tests
passed, including six new export tests. Retained probe verification passed.
Claim rendering still reports zero of 18 completion requirements verified.
The generated artifacts are reproducible and are not committed as new model
receipts. Original raw evidence, annotations, model locks and plans are unchanged.

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
python scripts/demo_layout_review.py --export-crops --output outputs/crop-review
```

This is replay of retained learned extraction on an authored synthetic PDF,
not fresh inference or a benchmark result. The exporter expects a report from
that verified pipeline. Digests check consistency, not authenticity or semantic
support. Bounding rectangles may include pixels outside a nonrectangular polygon.
No masked or rotated crop processing is claimed. The four-match retrieval limit
also bounds export count. Fresh Docling inference was unavailable locally;
no new model download or paid service was used.

## Research and next step

A Google search on December 8 surfaced Docling release and provenance sources.
The official [v2.157.0 release](https://github.com/docling-project/docling/releases/tag/v2.157.0)
was published December 8 at 06:31:58 UTC. It adds trained form-field keying and
bounds pages in flight in the threaded PDF pipeline. These are upstream changes,
not capabilities implemented or measured here. Our engineering inference is that
richer learned extraction makes independently inspectable source regions useful.
Today's export supplies that concrete inspection gap without changing the model.

Next: use these exact crop bytes and frames in a separately versioned converter
probe, retain its raw output and verify mapping back to the original raster.
Do not relabel today's export as crop-model evidence. Local database tests were
not run; the existing CI persistence job covers them.

The preceding CI run reported zero billable milliseconds and a 47-second run
duration. Remaining account/ChatGPT quotas are not exposed. This run used a small
local test workload. No hosting deployment was needed.

Implementation and tests prepared with AI assistance.
