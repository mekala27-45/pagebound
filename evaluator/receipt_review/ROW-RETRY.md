# Selective row OCR on the December 19 development sample

Use all six training JPEGs and the frozen masked first pass from
[the context experiment](../../docs/SROIE-CONTEXT-OCR-2026-12-19.md).
This diagnostic deliberately includes simulated wins, with known first
pass outcomes. No new holdout, tuning, payment or export decisions.

* Keep first-pass context proposals. On abstention, locate every TOTAL
  token, including a trailing colon. If there are zero or more than three,
  stop. Never choose a subset of competing labels.
* Take a full-width strip per anchor, extending half a label height above
  and below, clipped to the page. Double both dimensions with bicubic
  interpolation. Run the same English Tesseract binary and model with
  single-line mode 7, one thread and a 30-second timeout per strip.
* Preserve all OCR words in order, mask with the existing vocabulary and
  bind each strip and raw output by SHA-256. Report errors as unresolved.
  Check each reread has exactly one TOTAL overlapping the source anchor.
  Require a complete recognized price row or a complete auxiliary row.
  A suggestion requires one final amount and every other row explained.
  Keep conflicting, missing and duplicate final rows unresolved.
* Freeze masked observations before scoring. Compare context alone with
  the selective retry on the same inputs. Count exact, wrong, abstentions,
  unknown references, paired transitions and extra OCR calls. Record
  costs as calls and processed pixels. Do not infer reviewer time saved.
