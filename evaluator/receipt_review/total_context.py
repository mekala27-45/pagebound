"""Test whether complete auxiliary rows explain repeated TOTAL words on training data."""
import argparse
import json
from collections import Counter

from . import sroie
from .word_groups import grouped_amount, row_parts, score, split_words


def auxiliary(parts):
    if not parts or len(parts) < 2:
        return False
    name = " ".join(parts[:-1]).rstrip(": ")
    if name in {"TOTAL QTY", "TOTAL QUANTITY"}:
        return parts[-1].isascii() and parts[-1].isdecimal()
    value = parts[-1]
    if parts[-2] == "RM":
        name = " ".join(parts[:-2]).rstrip(": ")
        value = "RM " + value
    return name in {"SUB TOTAL", "TOTAL GST", "TAX TOTAL"} and sroie.cents(value) is not None


def proposal(words, boxes):
    """Discount only unambiguous non-final labels. Keep all boxes in place."""
    if sroie.predict(words, boxes)[0] != "multiple_labels":
        return grouped_amount(words, boxes)
    tokens = [" ".join(word.upper().split()) for word in words]
    masked = tokens.copy()
    for i, token in enumerate(tokens):
        if token.rstrip(": ") == "TOTAL" and auxiliary(row_parts(tokens, boxes, i)):
            masked[i] = "?"
    return grouped_amount(masked, boxes)


def compare(rows, *, simulate):
    pairs = Counter()
    changed = {}
    unknown = 0
    for key, row in rows.items():
        words, boxes = row["words"], row["bboxes"]
        if simulate:
            words, boxes = split_words(words, boxes)
        before = grouped_amount(words, boxes)
        after = proposal(words, boxes)
        reference = sroie.cents(row["entities"].get("total"))
        unknown += reference is None
        pair = score(before, reference), score(after, reference)
        pairs[pair] += 1
        if before != after:
            changed[key] = dict(baseline_cents=before, proposal_cents=after,
                                reference_cents=reference, outcome=pair[1])

    result = dict(receipts=len(rows), unknown_gold=unknown, changed=changed,
                  pairs={f"{a}->{b}": n for (a, b), n in pairs.items()})
    for i, rule in enumerate(("grouped", "context")):
        result[rule] = {outcome: sum(n for pair, n in pairs.items() if pair[i] == outcome)
                        for outcome in ("exact", "wrong", "missing", "unknown")}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="fetch training annotations")
    args = parser.parse_args()
    plan = json.loads(sroie.PLAN.read_text())
    train = sroie.read(sroie.ROOT / "outputs/sroie", plan, "train", args.fetch)
    result = dict(train_sha256=plan["sha256"]["train"],
                  annotated=compare(train, simulate=False),
                  simulated_whitespace=compare(train, simulate=True))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
