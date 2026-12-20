"""Build a local review queue from archived CORD development predictions."""
import argparse
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path

from .run import BLOBS, ROOT, REV, decide, read_rows
from pagebound.receipt import _LABELS, _same_row, rupiah


def bounds(item):
    xs, ys = zip(*item["quad"])
    return min(xs), min(ys), max(xs), max(ys)


def review(boxes, width, height):
    """Describe evidence without deciding a total or consulting a reference."""
    result = decide(boxes, width, height)
    if result["status"] != "review":
        return None
    ticket = {"reason": result["reason"]}
    if result["reason"] in {"invalid_box", "invalid_geometry"}:
        return ticket
    evidence = result["evidence"]

    def field(name):
        labels = [e for e in evidence
                  if " ".join(e["text"].strip().casefold().rstrip(".: ").split()) in _LABELS[name]]
        if len(labels) != 1:
            return None
        return labels[0]

    def describe(item):
        return {"index": item["index"], "quad": item["quad"],
                "score": boxes[item["index"]].get("score"),
                "amount": rupiah(item["text"])}

    def row(label):
        return [describe(e) for e in evidence if _same_row(bounds(label), bounds(e))]

    label = field("total")
    if label is None:
        return ticket
    ticket["label"] = describe(label)
    ticket["right"] = row(label)
    index = label["index"] + 1
    if index < len(boxes):
        ticket["next"] = describe(dict(boxes[index], index=index))
    if result["reason"] == "payment_conflict":
        # The frozen guard checked both payment fields before returning this reason.
        for key in ("cash", "change"):
            ticket[key], = row(field(key))
        ticket["zero_pair"] = ticket["cash"]["amount"] == ticket["change"]["amount"] == 0
    return ticket


def candidate(ticket, source):
    if source == "next":
        return ticket.get("next", {}).get("amount") or None
    right = ticket.get("right", [])
    return (right[0]["amount"] or None) if len(right) == 1 else None


def summarize(queue, refs):
    """Count reference matches for inspection only, including absent candidates."""
    reasons = defaultdict(Counter)
    comparisons = Counter()
    for rid, ticket in queue.items():
        counts = reasons[ticket["reason"]]
        counts["reviews"] += 1
        if ticket["reason"] == "reading_order_conflict":
            adjacent = candidate(ticket, "next")
            if adjacent is None:
                comparisons["no_positive_next"] += 1
            elif adjacent == candidate(ticket, "right"):
                comparisons["equal_amounts"] += 1
            else:
                comparisons["different_amounts"] += 1
        if ticket.get("zero_pair"):
            counts["zero_pairs"] += 1
        expected = refs[rid]["gold"]["total"]
        if expected is None:
            counts["unknown"] += 1
            continue
        for source in ("next", "right"):
            value = candidate(ticket, source)
            status = "absent" if value is None else "exact" if value == expected else "wrong"
            counts[f"{source}_{status}"] += 1
    return dict(revision=REV, split="dev", receipts=len(refs), reviews=len(queue),
                reasons=dict(reasons), order_comparison=comparisons,
                zero_payment_pairs=sum(t.get("zero_pair", False) for t in queue.values()))


def render(queue):
    """Offline, read-only evidence. Keep OCR text and reference values out."""
    def show(item, label=False):
        if not item:
            return "Missing"
        value = item["amount"]
        text = "Total" if label else "Unparsed" if value is None else f"{value:,}"
        confidence = item["score"]
        score = f"{confidence:.3f}" if type(confidence) in (float, int) else "?"
        x, y, _, _ = bounds(item)
        return f"{text} <small>box {item['index']} at ({x}, {y}) · score {score}</small>"

    rows = []
    for rid, ticket in sorted(queue.items(), key=lambda pair: pair[1]["reason"]):
        right = ticket.get("right", [])
        candidates = "<hr>".join(show(item) for item in right)
        if "label" not in ticket:
            cells = '<td colspan="3">Check the original receipt for a unique total label.</td>'
        else:
            cells = (f"<td>{show(ticket['label'], True)}</td><td>{show(ticket.get('next'))}</td>"
                     f"<td>{candidates or 'Missing'}</td>")
        payment = ""
        if "cash" in ticket:
            payment = f"Cash {show(ticket['cash'])} Change {show(ticket['change'])}"
        reason = escape(ticket["reason"].replace("_", " "))
        rows.append(f"<tr><th>{escape(rid)}<small>{reason}</small></th>{cells}<td>{payment}</td></tr>")
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<title>Pagebound | Receipt review</title>
<style>body{font:16px system-ui;color:#173042;margin:3%;background:#f6f8fa}
table{width:100%;border-collapse:collapse;background:white;text-align:left}
thead{position:sticky;top:0;background:#163852;color:white}
td,th{padding:14px;border-bottom:1px solid #d3dee5;vertical-align:top}
small{display:block;color:#43637a;font-weight:400;margin-top:4px}
hr{border:0;border-top:1px solid #ddd}tr:hover{background:#e2f4ef}</style>
<h1>Receipts awaiting review</h1>
<p>CORD development set · Archived RapidOCR · Whole IDR · No entries exported</p>
<p>Compare the next OCR box with every box to the right on the same row.
Coordinates give the upper left corner in pixels. Scores are rounded. Verify against the original receipt.</p>
<table><thead><tr><th>Receipt and reason</th><th>Label</th><th>Next box</th>
<th>On the same row</th><th>Conflicting payment</th></tr></thead><tbody>
""" + "\n".join(rows) + "</tbody></table></html>\n"


def run(cache, output, fetch=False):
    ocr = read_rows(cache, "dev", "ocr", fetch)
    refs = read_rows(cache, "dev", "gold", fetch)
    if ocr.keys() != refs.keys():
        raise ValueError("Receipt IDs differ")
    queue = {}
    for rid in sorted(ocr):
        ticket = review(ocr[rid]["boxes"], refs[rid]["width"], refs[rid]["height"])
        if ticket is not None:
            queue[rid] = ticket
    output.mkdir(parents=True, exist_ok=False)
    (output / "queue.json").write_text(json.dumps(queue, indent=2) + "\n")
    (output / "index.html").write_text(render(queue), encoding="utf-8")
    summary = summarize(queue, refs)
    summary["input_blobs"] = {k: v for k, v in BLOBS.items() if k.startswith("dev-")}
    (output / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--cache", type=Path, default=ROOT / "outputs/cord")
    cli.add_argument("--fetch", action="store_true", help="Fetch missing pinned dev files")
    args = cli.parse_args()
    print(json.dumps(run(args.cache, args.output, args.fetch), indent=2))
