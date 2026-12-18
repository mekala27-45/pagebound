# Source-bound layout review, December 5, 2026

## Problem and acceptance criteria

Document reviewers need to locate extracted evidence on the right page. The
adapter accepted both the requested source page and page 1, then assigned every
accepted region the requested page's identity. A two-page export normalized for
page 2 could therefore present page 1 text as page 2 evidence. Single-page scan
conversion explains why page 1 must sometimes be accepted, but that mapping must
be explicit. A second issue used original page height when converting bottom-left
coordinates from a scan PDF expanded by rotation.

Acceptance: isolate one converted page, retain explicit single-page conversion,
reject malformed page numbers, use the scan PDF coordinate frame, preserve table
header structure, and provide a repeatable local path to inspect searchable
evidence without rerunning a model.

## Observed baseline and change

At `33ade56c7e6a8b6256fdc492c5b8d7365306606e`, all 34 existing contracts passed.
The new 10-method layout regression suite failed with 14 failing subtests and
11 errors, including the unsupported explicit-mapping keyword. More directly,
the two-page fixture returned two regions for page 2 where only one belongs.

The adapter now filters one exact converted page, binds that mapping into region
identity, and uses half the scan raster height for the existing 144-DPI scan PDF
conversion. An authored 110-point scan of a 100-point source places the test box
at y=140..180 pixels rather than y=120..160. Digital transforms are unchanged.
This is not a generic arbitrary-DPI or crop-coordinate adapter.

The demo verifies existing probe receipts, renders the exact authored PDF, then
normalizes and indexes the retained Docling output. It returns source and raster
digests, page-bound polygons, predicted table headers and BM25 matches. A query
without lexical matches abstains. Matching evidence is not a semantic verdict.

## Recent primary-source context

- [Docling v2.155.0](https://github.com/docling-project/docling/releases/tag/v2.155.0),
  published November 30, adds Granite Docling v2 presets and a crop-based layout
  path. It also preserves native line cells when word cells are absent.
- [Docling v2.156.0](https://github.com/docling-project/docling/releases/tag/v2.156.0),
  published December 2, changes the default VLM preset to Granite Docling V2 500M.

These releases make conversion-frame assumptions and pinned model identities
especially relevant. This increment fixes a demonstrated gap in the existing
adapter; it does not claim compatibility with the new crop path or upgrade the
frozen worker. A future v2 comparison needs separate receipts and an explicit
mapping from crop coordinates before any quality claim.

## Local validation

Python 3.12.16, pypdfium2 5.13.0 and Pillow 13.0.0 were already available. No model
weights, new dataset, database, GPU or paid API were used.

```sh
python scripts/validate.py
python -m unittest discover -s tests/demo -v
python scripts/check_probes.py
python scripts/render_claims.py
git diff --check
```

Observed: 47 dependency-free tests passed with no skips. Two end-to-end demo
tests passed, including identical JSON from two independent output directories
and an unmatched query returning no evidence. Retained probe checks passed with
zero benchmark trials. Claim rendering kept all 18 completion requirements
incomplete. New CI results must be checked separately after publication.

The demo indexed two retained regions and returned the six-cell pressure table
first for `SYN-PROBE pressure`. This is one development fixture, not a quality
benchmark or evidence of external adoption. Original probes, locks, raw outputs,
evaluation plans and annotations were not edited. Local database/persistence and
fresh inference tests were not run in this increment.

### CI follow-up

At `ce31383`, the PR workflow passed all three jobs, but the duplicate push
workflow exposed a cross-process reproducibility defect. Hash seeds 1 and 2
produced top BM25 scores of 2.597575184113007 and 2.5975751841130066. Query tokens
were summed in set iteration order. Sorting them now gives a deterministic
addition order; the end-to-end regression explicitly uses both seeds.

The existing probe workflow also ran automatically because the extraction
directory changed. It failed before inference: setup rewrote `locks/worker.lock`
before the retained-receipt test checked its hash. Contract tests now precede
that rewrite, and the automatic extraction trigger is limited to the OCR model
wrapper. Layout-only changes no longer start fresh inference. Drafts run the
contract workflow through the PR event, avoiding duplicate push/PR runs. The
failed runs are retained as [47533339291](https://github.com/mekala27-45/pagebound/actions/runs/47533339291)
and [47533339278](https://github.com/mekala27-45/pagebound/actions/runs/47533339278).
No heavy probe rerun is needed to validate the layout fix.

## Next step

Add a separately registered multi-page layout fixture with a nonzero crop origin,
then compare native extraction and learned extraction on page/cell attribution.
Keep review correctness separate from retrieval and geometry validity.

Implementation and tests prepared with AI assistance; measurements above describe
executed checks, not manual authorship or unaided work.
