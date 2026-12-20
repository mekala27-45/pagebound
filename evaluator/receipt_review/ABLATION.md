# CORD total review ablation, 2026-12-15

Does the complete guard prevent more incorrect staged totals than a confidence
check alone? At what cost in correct totals and manual reviews?

Use the [pilot inputs and attribution](PROTOCOL.md) and the
[frozen ID list and hashes](ablation.json). Take every remaining sorted test
ID after the first 32 used on December 14. Development used only the separate
100 validation IDs. These 68 cases are new to this policy comparison. The
archive was already available and loaded for the first pilot, so this is a
nonrandom follow-up within one public archive, with no independent blind set.
No replacement, retuning, fresh inference, or change to defaults.

1. **Baseline** uses the next box after the unique total label.
2. **Confidence** copies that decision and vetoes an accept unless the label
   and adjacent price both have numeric scores in [0.90, 1]. No spatial or
   payment checks. Never rescue a review.
3. **Full** runs the frozen guard, including payment reconciliation.

Decide all three on identical archived RapidOCR boxes and image dimensions
before looking up normalized totals. Simulate staging in memory only. For
each arm count correct, wrong, unknown staged and review. Also report all
unknown references including reviews. Count every ordered outcome transition
from baseline to confidence, baseline to full and confidence to full, including
unchanged outcomes. Count changed amounts among pairs that both stage.
Reject missing IDs, overlaps, or drift. Publish only IDs, outcomes, reason
codes and aggregate counts. One pass, no timing or significance claims.
