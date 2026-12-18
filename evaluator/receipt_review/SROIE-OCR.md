# SROIE word-box replay protocol · December 18

Can the two frozen [candidate rules](SROIE.md) still find a total when
Tesseract supplies the words and geometry? No payment checks or exports.

* Keep the three annotation-only same-row wins and the shared wrong
  agreement as **diagnostics**. Score separately on the next eight vendor
  groups (ranks 33–40 from the December 17 selection). No overlap with
  the first 32, training prefixes or supplementary IDs. No replacements.
* Source: Huang et al., ICDAR 2019 SROIE, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  Use the [jsdnrs viewer JPEGs](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE/tree/bffe40c26759f3376ec2b3ae9031dbba54cd587c).
  Match by key, never by JSONL position. Require the pinned revision,
  row key, dimensions, words, boxes, entities and JPEG SHA-256 before OCR.
  These are viewer derivatives. Byte parity with competition originals
  is unknown. Do not substitute other scans.
* Run Tesseract 5.5.0 once per image on one CPU thread, English, PSM 6,
  no preprocessing. Preserve level-5 nonempty words in TSV order. Neither
  join words nor filter by confidence. Freeze all outputs before scoring.
  Use the identical stream for both rules. Keep original images and TSVs
  local. For replay retain geometry, recognized label tokens and normalized
  positive two-decimal amounts only. Replace other text with a placeholder
  without removing boxes. Check candidate parity before saving.
* Compute both predictions before reading reference totals for scoring.
  Report paired exact, wrong, missing (simulated review), unscorable
  candidates and unknown references separately by split. For abstentions
  distinguish absent labels, ambiguous labels, invalid geometry, no unique
  spatial or sequential candidate and unparseable amounts. These track
  where selection stopped, without assigning a causal OCR error.
* For comparison run the unchanged rules on the annotations for those
  same IDs. Keep diagnostics separate. No tuning or inference about
  production accuracy, reviewer time or the population of vendors.
