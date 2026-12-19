"""Replay row context on six selected SROIE training receipts."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from . import sroie, sroie_ocr, total_context
from .sroie_ocr import digest
from .word_groups import grouped_amount, score

PLAN = Path(__file__).with_suffix(".json")
FOLDER = sroie.ROOT / "artifacts/receipt-review"
SIMULATION = FOLDER / "2026-12-19-context.json"
STREAMS = FOLDER / "2026-12-19-context-words.json"
STREAMS_SHA256 = "d1a8ecc7cbae032789318fc7ab188a1618d15f4b696a089ac08cdaee74255039"
VOCAB = set("TOTAL GRAND NET FINAL RM (RM) ROUNDED PAYABLE AMOUNT SUB QTY QUANTITY TAX GST".split())


def select(plan):
    for path, expected in plan["sources"].items():
        if digest(sroie.ROOT / path) != expected:
            raise ValueError(f"Source changed: {path}")
    changed = json.loads(SIMULATION.read_bytes())["simulated_whitespace"]["changed"]
    wins = [k for k, v in changed.items() if v["baseline_cents"] is None and v["outcome"] == "exact"]
    ids = sorted(wins, key=lambda k: sha256(k.encode()).digest())[:6]
    if len(ids) != 6 or set(ids) != set(plan["images"]):
        raise ValueError("Unexpected training selection")
    return {k: changed[k]["reference_cents"] for k in ids}


def mask(word):
    token = word.upper()
    if token.rstrip(":") in VOCAB or token == ":":
        return token
    if word.isascii() and word.isdecimal():
        return "1"  # Only the presence of a count matters.
    value = sroie.cents(word)
    return "?" if value is None else f"{value // 100}.{value % 100:02d}"


def project(words, boxes):
    masked = [mask(w) for w in words]
    for rule in (grouped_amount, total_context.proposal):
        if rule(words, boxes) != rule(masked, boxes):
            raise ValueError("Masking changed a proposal")
    return masked


def capture(cache, plan, ids):
    # Reuse engine, model and JPEG checks. The older projection drops tax and quantity labels.
    records = sroie_ocr.capture(cache, ids, plan)["records"]
    for key, record in records.items():
        path = cache / f"{key}.tsv"
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != record["tsv_sha256"]:
            raise ValueError(f"OCR changed: {key}")
        rows = csv.DictReader(raw.decode().splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
        words = [r["text"].strip() for r in rows if r["level"] == "5" and r["text"].strip()]
        boxes = record["stream"][1]
        record["stream"] = [project(words, boxes), boxes]
    return {"plan_sha256": digest(PLAN), "records": records}


def replay(artifact, references):
    records = artifact["records"]
    if artifact["plan_sha256"] != digest(PLAN) or records.keys() != references.keys():
        raise ValueError("Unexpected OCR artifact")
    details = {}
    pairs = Counter()
    for key, gold in references.items():
        words, boxes = records[key]["stream"]
        label = sroie.predict(words, boxes)[0]
        if label == "invalid_geometry" or words != [mask(w) for w in words]:
            raise ValueError(f"Invalid masked stream: {key}")
        before = grouped_amount(words, boxes)
        after = total_context.proposal(words, boxes)
        details[key] = dict(label=label, words=len(words), grouped_cents=before,
                            context_cents=after, reference_cents=gold,
                            grouped=score(before, gold), context=score(after, gold))
        pairs[f"{details[key]['grouped']}->{details[key]['context']}"] += 1
    summary = dict(receipts=len(details), pairs=pairs,
                   unknown_gold=sum(v is None for v in references.values()))
    for rule in ("grouped", "context"):
        counts = Counter(row[rule] for row in details.values())
        summary[rule] = {k: counts[k] for k in ("exact", "wrong", "missing", "unknown")}
    return dict(selected_training=summary, rows=details)


def load_report(path):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != STREAMS_SHA256:
        raise ValueError("Archived OCR changed")
    report = replay(json.loads(raw), select(json.loads(PLAN.read_bytes())))
    report["streams_sha256"] = STREAMS_SHA256
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="CACHE", help="capture once from local JPEGs")
    parser.add_argument("--streams", type=Path, default=STREAMS)
    args = parser.parse_args()
    if args.capture:
        plan = json.loads(PLAN.read_bytes())
        references = select(plan)
        if args.streams.exists():
            raise FileExistsError(args.streams)
        artifact = capture(args.capture, plan, list(references))
        with args.streams.open("x") as out:
            print(json.dumps(artifact, separators=(",", ":")), file=out)
        return
    report = load_report(args.streams)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
