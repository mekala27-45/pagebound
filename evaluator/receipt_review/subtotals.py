"""Audit subtotal and payment arithmetic on SROIE training annotations."""

import argparse
import json
from collections import Counter

from . import sroie
from .word_groups import grouped_amount

FIELDS = {
    "SUB-TOTAL": "subtotal",
    "COUPON DISCOUNT": "coupon",
    "GRAND TOTAL": "grand_total",
    "PAYMENT": "payment",
    "CHANGE DUE": "change",
}


def extract(words, boxes):
    """Require one distinct amount per named row, without using the reference."""
    if sroie.predict(words, boxes)[0] == "invalid_geometry":
        return None
    fields = {}
    used = set()
    for i, word in enumerate(words):
        field = FIELDS.get(" ".join(word.upper().split()).rstrip(": "))
        if field is None:
            continue
        if field in fields:
            return None
        right = sorted(
            (j for j, box in enumerate(boxes) if sroie._same_row(boxes[i], box)),
            key=lambda j: boxes[j][0],
        )
        if (
            len(right) == 2
            and words[right[0]].strip() == ":"
            and boxes[right[0]][2] <= boxes[right[1]][0]
        ):
            right = right[1:]
        if len(right) != 1 or right[0] in used:
            return None
        j = right[0]
        amount = sroie.cents(words[j])
        if amount is None:
            return None
        used.add(j)
        fields[field] = {"cents": amount, "label_box": i, "amount_box": j}
    return fields if len(fields) == len(FIELDS) else None


def audit(train):
    rows = []
    outcomes = Counter()
    for key, row in sorted(train.items()):
        words, boxes = row["words"], row["bboxes"]
        fields = extract(words, boxes)
        if fields is None:
            continue
        grouped = grouped_amount(words, boxes)
        values = {field: evidence["cents"] for field, evidence in fields.items()}
        grand = values["grand_total"]
        after_coupon = values["subtotal"] - values["coupon"]
        net_paid = values["payment"] - values["change"]
        reference = sroie.cents(row["entities"].get("total"))
        matches = [k for k in ("subtotal", "grand_total") if values[k] == reference]
        outcome = "unknown" if reference is None else "+".join(matches) or "other"
        outcomes[outcome] += 1
        rows.append(
            {
                "id": key,
                "fields": fields,
                "grouped_cents": grouped,
                "after_coupon_cents": after_coupon,
                "net_paid_cents": net_paid,
                "both_match_grand_total": after_coupon == net_paid == grand,
                "reference_cents": reference,
                "reference_matches": outcome,
            }
        )
    return {
        "training_receipts": len(train),
        "complete": len(rows),
        "incomplete_or_ambiguous": len(train) - len(rows),
        "both_match_grand_total": sum(r["both_match_grand_total"] for r in rows),
        "reference_matches": outcomes,
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="download missing training annotations"
    )
    args = parser.parse_args()
    plan = json.loads(sroie.PLAN.read_text())
    train = sroie.read(sroie.ROOT / "outputs/sroie", plan, "train", args.fetch)
    result = audit(train)
    result["train_sha256"] = plan["sha256"]["train"]
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
