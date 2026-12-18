"""Frozen SROIE geometry pilot using public annotations only."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import urllib.request

from .run import ROOT
from pagebound.receipt import _same_row

PLAN = Path(__file__).with_name("sroie.json")
LABELS = {"TOTAL", "GRAND TOTAL", "TOTAL RM", "TOTAL (RM)", "TOTAL PAYABLE",
          "TOTAL AMOUNT", "FINAL TOTAL", "NET TOTAL", "TOTAL ROUNDED"}
PRICE = re.compile(r"(?:RM\s*)?([0-9]+|[0-9]{1,3}(?:,[0-9]{3})*)\.([0-9]{2})", re.I)


def cents(text):
    match = PRICE.fullmatch(text.strip()) if isinstance(text, str) else None
    if match:
        return int(match[1].replace(",", "")) * 100 + int(match[2])
    return None


def vendor(row):
    return re.sub("[^A-Z0-9]", "", row["entities"]["company"].upper())[:6]


def select(train, test, excluded, size):
    if train.keys() & test.keys() or not set(excluded) <= test.keys():
        raise ValueError("Split overlap or unknown supplementary ID")
    seen = {vendor(r) for r in train.values()}
    ids = []
    for key in sorted(test, key=lambda k: hashlib.sha256(k.encode()).digest()):
        group = vendor(test[key])
        if key in excluded or len(group) < 6 or group in seen:
            continue
        seen.add(group)
        ids.append(key)
    if len(ids) < size:
        raise ValueError("Insufficient distinct vendors")
    return ids[:size], len(ids)


def read(cache, plan, split, fetch):
    path = cache / (split + ".jsonl")
    if fetch and not path.exists():
        url = f"https://raw.githubusercontent.com/jsdnrs/ICDAR2019-SROIE/{plan['revision']}"
        with urllib.request.urlopen(f"{url}/data/{split}/metadata.jsonl", timeout=30) as stream:
            raw = stream.read(2_000_001)
    else:
        raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan["sha256"][split]:
        raise ValueError("Unexpected annotation digest")
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)
    rows = [json.loads(line) for line in raw.splitlines()]
    indexed = {r["key"]: r for r in rows}
    if len(indexed) != len(rows):
        raise ValueError("Duplicate receipt")
    return indexed


def predict(words, boxes):
    """Use the same unique label and amount parser in both arms."""
    if len(words) != len(boxes) or any(
        len(b) != 4 or not all(type(x) is int for x in b)
        or b[0] >= b[2] or b[1] >= b[3] for b in boxes
    ):
        return "invalid_geometry", None, None
    labels = [i for i, w in enumerate(words)
              if " ".join(w.upper().split()).rstrip(": ") in LABELS]
    if len(labels) != 1:
        return "multiple_labels" if labels else "no_label", None, None
    i = labels[0]
    adjacent = cents(words[i+1]) if i+1 < len(words) else None
    right = [j for j, b in enumerate(boxes) if _same_row(boxes[i], b)]
    spatial = cents(words[right[0]]) if len(right) == 1 else None
    return "unique_label", adjacent or None, spatial or None


def evaluate(test, ids):
    predictions = {k: predict(test[k]["words"], test[k]["bboxes"]) for k in ids}
    rows = []
    for key, (label, adjacent, spatial) in predictions.items():
        gold = cents(test[key]["entities"].get("total"))

        def outcome(value):
            if value is None:
                return "missing"
            if gold is None:
                return "unknown"
            return "exact" if value == gold else "wrong"

        rows.append(dict(id=key, label=label, known=gold is not None,
                         next_box=outcome(adjacent), same_row=outcome(spatial),
                         agree=adjacent is not None and adjacent == spatial))
    report = dict(n=len(rows), unknown_gold=sum(not r["known"] for r in rows),
                  labels=Counter(r["label"] for r in rows),
                  pairs=Counter(f"{r['next_box']}->{r['same_row']}" for r in rows),
                  disagreement_or_missing=sum(not r["agree"] for r in rows),
                  wrong_agreements=sum(r["agree"] and r["next_box"] == "wrong" for r in rows))
    for name in ("next_box", "same_row"):
        counts = Counter(r[name] for r in rows)
        report[name] = {k: counts[k] for k in ("exact", "wrong", "missing", "unknown")}
        report[name]["manual_review"] = counts["missing"]
    return {"summary": report, "rows": rows}


def run(cache, fetch=False):
    plan = json.loads(PLAN.read_text())
    policy = ROOT / "src/pagebound/receipt.py"
    if hashlib.sha256(policy.read_bytes()).hexdigest() != plan["sha256"]["policy"]:
        raise ValueError("Geometry policy changed")
    train, test = (read(cache, plan, k, fetch) for k in ("train", "test"))
    ids, eligible = select(train, test, plan["supplementary"], 32)
    if ids != plan["ids"] or eligible != plan["eligible"]:
        raise ValueError("Sample changed")
    result = evaluate(test, ids)
    result["plan_sha256"] = hashlib.sha256(PLAN.read_bytes()).hexdigest()
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=ROOT / "outputs/sroie")
    cli.add_argument("--fetch", action="store_true")
    args = cli.parse_args()
    print(json.dumps(run(args.cache, args.fetch), sort_keys=True, indent=2))
