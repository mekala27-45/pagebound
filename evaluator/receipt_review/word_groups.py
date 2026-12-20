"""Compare receipt total candidates on SROIE training annotations only."""
import argparse
import json
from collections import Counter
from itertools import pairwise

from . import sroie


def grouped_amount(words, boxes):
    """Require a complete label and one price across the entire row."""
    status, _, _ = sroie.predict(words, boxes)
    if status != "unique_label":
        return None
    tokens = [" ".join(word.upper().split()) for word in words]
    anchor = next(i for i, token in enumerate(tokens) if token.rstrip(": ") in sroie.LABELS)
    parts = row_parts(tokens, boxes, anchor)
    if not parts:
        return None
    # A separate currency token belongs to the price, including after a colon.
    if len(parts) >= 3 and parts[-2] == "RM":
        parts[-2:] = ["RM " + parts[-1]]
    if " ".join(parts[:-1]).rstrip(": ") not in sroie.LABELS:
        return None
    return sroie.cents(parts[-1]) or None


def row_parts(tokens, boxes, anchor):
    """Collect a non-overlapping row in page order around one label."""
    _, top, _, bottom = boxes[anchor]
    row = []
    for i, (left, y, right, end) in enumerate(boxes):
        overlap = min(bottom, end) - max(top, y)
        if 2 * overlap >= min(bottom - top, end - y):
            row.append((left, right, tokens[i]))
    row.sort()
    if any(a[1] > b[0] for a, b in pairwise(row)):
        return None
    return [token for _, _, token in row]


def split_words(words, boxes):
    """Simulate whitespace segmentation with equal-width slices of each box."""
    if sroie.predict(words, boxes)[0] == "invalid_geometry":
        return words, boxes
    tokens, bounds = [], []
    for word, box in zip(words, boxes):
        left, top, right, bottom = box
        parts = word.split()
        n = len(parts)
        if n < 2 or right - left < n:
            tokens.append(word)
            bounds.append(box)
            continue
        edges = [left + (right - left) * j // n for j in range(n + 1)]
        tokens.extend(parts)
        bounds.extend([a, top, b, bottom] for a, b in pairwise(edges))
    return tokens, bounds


def score(amount, gold):
    if amount is None:
        return "missing"
    if gold is None:
        return "unknown"
    return "exact" if amount == gold else "wrong"


def compare(rows, *, simulate):
    pairs = Counter()
    unknown = 0
    for row in rows:
        words, boxes = row["words"], row["bboxes"]
        if simulate:
            words, boxes = split_words(words, boxes)
        baseline = sroie.predict(words, boxes)[2]
        grouped = grouped_amount(words, boxes)
        gold = sroie.cents(row["entities"].get("total"))
        unknown += gold is None

        pairs[score(baseline, gold), score(grouped, gold)] += 1
    result = {"receipts": sum(pairs.values()), "unknown_gold": unknown,
              "pairs": {f"{a}->{b}": n for (a, b), n in pairs.items()}}
    for i, rule in enumerate(("same_row", "grouped")):
        result[rule] = {key: sum(n for pair, n in pairs.items() if pair[i] == key)
                        for key in ("exact", "wrong", "missing", "unknown")}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="download missing training annotations")
    args = parser.parse_args()
    plan = json.loads(sroie.PLAN.read_text())
    train = sroie.read(sroie.ROOT / "outputs/sroie", plan, "train", args.fetch)
    report = {"train_sha256": plan["sha256"]["train"],
              "annotated": compare(train.values(), simulate=False),
              "simulated_whitespace": compare(train.values(), simulate=True)}
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
