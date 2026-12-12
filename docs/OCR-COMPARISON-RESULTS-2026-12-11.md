# Four-case local OCR comparison

## What changed

Pagebound now has a repeatable comparison of uniform-block (PSM 6) and sparse-text
(PSM 11) OCR. The four new authored images, exact labels, engine/model hashes,
execution code and scoring rules were published in
[bc0a5cf](https://github.com/mekala27-45/pagebound/commit/bc0a5cf33846f9a272939d7110a84847832a3d52)
before running either mode on these inputs. This fixes the prior lack of a
pre-inference comparison record; the older two-case retrospective results remain
untouched. No trial was retried or selected after seeing results.

## Measured results

Eight fresh local CPU calls completed: four fixed images times two modes. The
assistant ran these calls and the local tests in this session. Tesseract 5.5.0,
English LSTM, one thread, 30-second per-call bound. No paid inference or downloads.

| Mode | Word edits / reference words | Micro WER | Exact cases | Failed calls |
| --- | ---: | ---: | ---: | ---: |
| PSM 6, uniform block | 14 / 24 | 0.5833 | 2 / 4 | 0 |
| PSM 11, sparse text | 0 / 24 | 0 | 4 / 4 | 0 |

Both headings matched in both modes. PSM 6 returned valid empty recognition for
both ruled tables; all 14 missing words count as deletions. PSM 11 recognized the
table text, including the negative signs and units, in the specified row order.
This is a result on four synthetic smoke cases, not a claim of zero OCR error on
real documents. The cases share content and rendering style and are not four
independent samples of real-world performance. No confidence interval or engine
ranking is justified. Table structure and semantic support were not evaluated.

## Reproduce without a model

```sh
python evaluator/ocr_comparison/compare.py score --plan-sha256 cc89f5319bc0e68c6b45dd5bbefac4448d2666cb5112c787e4e7da1030837358 --output artifacts/ocr-comparison/2026-12-11
python scripts/validate.py
python -m unittest discover -s tests/demo -v
```

The [retained score](../artifacts/ocr-comparison/2026-12-11/score.json) binds the
receipt and plan; the receipt binds every raw TSV and stderr. Replay validates
the original image hashes, engine/model identity and all eight planned pairs.
It requires no local OCR engine. Missing or changed evidence fails validation.
The execution path retains failed/timeout output and suppresses an aggregate
mode score if any planned call fails. Tests exercise those failure paths using
mock process results, separately from the real measurements.

Fresh inference is optional and requires the exact pinned executable/model:

```sh
python evaluator/ocr_comparison/compare.py run --plan-sha256 cc89f5319bc0e68c6b45dd5bbefac4448d2666cb5112c787e4e7da1030837358 --tessdata /usr/share/tesseract-ocr/5/tessdata --output outputs/new-ocr-comparison
```

Use a new output directory. Replays are reproductions, not extra independent
samples. See the [frozen protocol](OCR-COMPARISON-PROTOCOL-2026-12-11.md).

## Validation and next step

Local Python 3.12.16: 79 contract tests and nine demo tests passed. Eight new
contract tests cover fixed commands, failed/timeout preservation, empty output,
input and evidence tampering, missing/duplicate trials, signs/units, malformed
TSV, and model-free replay. No local database integration test ran; repository
CI covers persistence separately. Full benchmark completion remains 0 of 18.

Next: add an explicit sparse-text option to the source-bound crop review demo,
retain both outcomes when comparing, and verify returned word polygons against
the original page. Keep the default unchanged until a separately frozen public
document comparison tests generalization. Do not tune on the held-out protocol.

Primary-source context: [Docling v2.158.0](https://github.com/docling-project/docling/releases/tag/v2.158.0)
was published December 10 at 16:23:53 UTC. Its missing-OCR-engine diagnostic and
partial VLM outcome changes reinforce the distinction between execution status
and output quality. This implementation applies that distinction to local
comparison receipts; it neither installs nor benchmarks that Docling release.

Google search was accessed. The connected local browser tool was unavailable;
the available cloud browser reached Claude's sign-in page, so no handoff was read
or posted. GitHub remained the source of truth. The upstream audit found Feast
7288 and LightRAG 4890 merged, with no new review requests on the remaining
initial queue. Other portfolio draft heads were unchanged and their checks green
apart from an intentionally skipped Scaleproof deployment.

Exact ChatGPT/account allowance is not exposed. The previous Pagebound CI took
48 seconds with zero billable milliseconds reported by GitHub's timing endpoint;
that is not a measurement of remaining Actions quota. This run used eight small
CPU inferences and normal checks, with no new paid resources.

Code, tests, synthetic inputs and documentation prepared with AI assistance.
