# Frozen geometry comparison · 17 December 2026

Can a reviewer find the correct total more often by reading across the
receipt than by taking the next annotated box? Compare both on identical
receipts before considering changes to the CORD dashboard.

## Provenance and selection

Huang et al., [ICDAR 2019 SROIE](https://doi.org/10.1109/ICDAR.2019.00244),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Use the [jsdnrs annotation conversion](https://github.com/jsdnrs/ICDAR2019-SROIE/tree/77c4c11490e3c4179ee22f86611569c71c04b5f9)
with rectangular coordinates, transcriptions and entity fields. The
[card](https://github.com/jsdnrs/ICDAR2019-SROIE/blob/77c4c11490e3c4179ee22f86611569c71c04b5f9/DATASET.md)
lists 626 training and 347 test receipts. The files have 626 and 361.
Exclude the 14 supplementary Task 3 IDs documented in that repository.
No images. Pagebound derives selection keys, paired outcomes and counts.

Inspect training label frequencies only to set the label list. Select
without using test words, boxes or totals. Sort test IDs by SHA-256 of the
UTF-8 ID. Group by the first six uppercase ASCII letters or digits after
stripping other characters from the company field. Skip short keys, all
training keys and repeated groups. Take the first 32 of 72 eligible groups.
The [manifest](sroie.json) binds input digests, IDs, exclusions and the
existing row predicate. This vendor proxy may merge names or miss aliases.
Disjointness applies to SROIE training keys only.

## Fixed comparison

* Geometry only, with annotated text and boxes. File order stands in for
  OCR order. No OCR accuracy, payment arithmetic or runtime export claims.
* Require a unique standalone label from the list in sroie.py. Ignore case,
  repeated whitespace and trailing colons. Both arms require positive amounts
  with two decimal places, optional RM and optional comma thousands groups.
* Compare the immediately following box with the unique box to the right
  overlapping at least half the shorter height. Count all right-hand boxes
  before parsing. Invalid geometry or ambiguous labels abstain in both arms.
* Decide every candidate before scoring against entity totals in integer
  cents. No replacements. Report exact, wrong, missing and unscorable
  candidates by arm over all 32. Count unknown references separately.
  A missing candidate requires simulated manual review. Also measure reviews
  if both arms must agree, including any wrong agreements. Retain every
  paired transition and all failures. No tuning on this sample.
