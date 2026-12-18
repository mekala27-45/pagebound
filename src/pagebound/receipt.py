"""Conservative total extraction from upright Indonesian receipt OCR boxes."""
import re

from .geometry import validate_polygon
from .identity import ContractError

_AMOUNT = re.compile(r"(?:rp\.?\s*)?([1-9][0-9]{0,2}([.,])[0-9]{3}(?:\2[0-9]{3})*|0|[1-9][0-9]*)", re.I)
_LABELS = {
    "total": {"total", "grand total", "grandtotal", "total bayar", "total belanja"},
    "cash": {"cash", "tunai", "pay cash"},
    "change": {"change", "changed", "kembali", "kembalian"},
}


def rupiah(text):
    """Whole rupiah only. Reject signs, leading zeros and mixed grouping."""
    match = _AMOUNT.fullmatch(text.strip())
    if match:
        digits = match[1].replace(",", "").replace(".", "")
        if len(digits) <= 12:
            return int(digits)
    return None


def _same_row(label, amount):
    _, top, right, bottom = label
    x, y, _, end = amount
    overlap = min(bottom, end) - max(top, y)
    return x >= right and overlap >= 0.5 * min(bottom - top, end - y)


def decide(boxes, width, height, *, guarded=True):
    """Keep source indices and pixel quads. Never infer a total from change alone."""
    labels = {name: [] for name in _LABELS}
    amounts, bounds, evidence = {}, [], set()

    def result(reason, value=None):
        return {"status": "review" if value is None else "accept", "reason": reason,
                "total_idr": value, "evidence": [
                    {"index": i, "text": boxes[i]["text"], "quad": boxes[i]["quad"]}
                    for i in sorted(evidence)]}

    for i, box in enumerate(boxes):
        if not isinstance(box, dict) or not isinstance(box.get("text"), str):
            return result("invalid_box")
        try:
            points = validate_polygon(box.get("quad"), width, height)
        except ContractError:
            return result("invalid_geometry")
        if len(points) != 4:
            return result("invalid_geometry")
        xs, ys = zip(*points)
        bounds.append((min(xs), min(ys), max(xs), max(ys)))
        text = box["text"].strip()
        key = " ".join(text.casefold().rstrip(".: ").split())
        for name, aliases in _LABELS.items():
            if key in aliases:
                labels[name].append(i)
                evidence.add(i)
        value = rupiah(text)
        if value is not None:
            amounts[i] = value

    if len(labels["total"]) != 1:
        return result("multiple_totals" if labels["total"] else "no_total")
    index = labels["total"][0]
    adjacent = amounts.get(index + 1)
    if adjacent is not None:
        evidence.add(index + 1)
    if not guarded:
        return result("next_box", adjacent) if adjacent else result("no_adjacent_price")

    def candidates(i):
        # Count all right-hand tokens, even unreadable prices and separate signs.
        found = [j for j, rect in enumerate(bounds) if j != i and _same_row(bounds[i], rect)]
        evidence.update(found)
        return found

    matched = candidates(index)
    if len(matched) != 1 or not amounts.get(matched[0]):
        return result("unclear_total_row")
    def reliable(i):
        score = boxes[i].get("score")
        return type(score) in (int, float) and 0.90 <= score <= 1

    if not reliable(matched[0]) or not reliable(index):
        return result("low_confidence")
    price = amounts[matched[0]]
    # A second check is available only when both payment fields are legible.
    paid = {}
    for field in ("cash", "change"):
        if len(labels[field]) == 1:
            row = candidates(labels[field][0])
            if (len(row) == 1 and row[0] in amounts and row != matched
                    and reliable(row[0]) and reliable(labels[field][0])):
                paid[field] = amounts[row[0]]
    if len(paid) == 2:
        if paid["cash"] - paid["change"] != price:
            return result("payment_conflict")
        if matched[0] != index + 1:
            return result("payment_confirmed_fallback", price)
    if matched[0] != index + 1:
        return result("reading_order_conflict")
    return result("row_agreement", price)
