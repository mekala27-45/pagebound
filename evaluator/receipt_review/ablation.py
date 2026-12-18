"""Replay three staging policies on the unused CORD test suffix."""
import argparse
import csv
import hashlib
import json
from collections import Counter
from itertools import combinations
from pathlib import Path

from .run import REV, ROOT, decide, read_rows
from pagebound.receipt import rupiah

ARMS = ("baseline", "confidence", "full")
PLAN = Path(__file__).with_suffix(".json")
PRIOR = ROOT / "artifacts/receipt-review/2026-12-14.json"


def check_split(ids, previous, ocr, refs):
    if (len(ids) != 68 or len(previous) != 32 or previous + ids != sorted(ocr)
            or ocr.keys() != refs.keys() or len(ocr) != 100):
        raise ValueError("Expected the 68 frozen IDs after the original 32")


def confidence_only(baseline, boxes):
    if baseline["status"] == "review":
        return baseline
    # Only the adjacent amount is numeric in accepted baseline evidence.
    price, = [item["index"] for item in baseline["evidence"]
              if rupiah(item["text"]) is not None]
    for index in (price - 1, price):
        score = boxes[index].get("score")
        if type(score) not in (int, float) or not 0.90 <= score <= 1:
            return dict(baseline, status="review", reason="low_confidence", total_idr=None)
    return baseline


def policies(boxes, width, height):
    baseline = decide(boxes, width, height, guarded=False)
    return {"baseline": baseline, "confidence": confidence_only(baseline, boxes),
            "full": decide(boxes, width, height, guarded=True)}


def outcome(result, expected):
    if result["status"] == "review":
        return "review"
    if expected is None:
        return "unknown"
    return "correct" if result["total_idr"] == expected else "wrong"


def score(decisions, refs):
    rows = []
    for rid, results in decisions.items():
        expected = refs[rid]["gold"]["total"]
        row = {"id": rid, "known": expected is not None}
        for arm in ARMS:
            row[arm] = outcome(results[arm], expected)
            row[arm + "_reason"] = results[arm]["reason"]
        rows.append(row)
    report = {"receipts": len(rows), "unknown_gold": sum(not r["known"] for r in rows),
              "arms": {}, "pairs": {}}
    for arm in ARMS:
        counts = Counter(row[arm] for row in rows)
        report["arms"][arm] = {k: counts[k] for k in ("correct", "wrong", "unknown", "review")}
    for a, b in combinations(ARMS, 2):
        transitions = Counter(f"{r[a]}->{r[b]}" for r in rows)
        changed = sum(d[a]["total_idr"] != d[b]["total_idr"] for d in decisions.values()
                      if d[a]["status"] == d[b]["status"] == "accept")
        report["pairs"][f"{a}->{b}"] = {"transitions": transitions, "changed_amounts": changed}
    return report, rows


def replay(cache, output, fetch=False):
    plan = json.loads(PLAN.read_text())
    for name, digest in plan["sha256"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen input changed: {name}")
    if REV != plan["revision"]:
        raise ValueError("Unexpected archive revision")
    ocr = read_rows(cache, "test", "ocr", fetch)
    refs = read_rows(cache, "test", "gold", fetch)
    ids = plan["ids"]
    check_split(ids, json.loads(PRIOR.read_text())["ids"], ocr, refs)
    decisions = {i: policies(ocr[i]["boxes"], refs[i]["width"], refs[i]["height"])
                 for i in ids}
    report, rows = score(decisions, refs)
    report["plan_sha256"] = hashlib.sha256(PLAN.read_bytes()).hexdigest()
    output.mkdir(parents=True, exist_ok=False)
    with (output / "paired.csv").open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    (output / "summary.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--cache", type=Path, default=ROOT / "outputs/cord")
    cli.add_argument("--fetch", action="store_true", help="Fetch missing pinned test files")
    args = cli.parse_args()
    print(json.dumps(replay(args.cache, args.output, args.fetch), indent=2))
