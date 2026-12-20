"""Evaluate fixed RapidOCR outputs. No runtime access to reference totals."""
import argparse
import csv
import hashlib
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from pagebound.receipt import decide

REV = "91300ba8a852cb0c2d10407abcbe39c9f2632bd3"
URL = f"https://raw.githubusercontent.com/Palakshchat15/doc-ai-receipts/{REV}/data"
BLOBS = {
    "dev-ocr": "ee249c1e6f72eb55816f95b75486f463458522ac",
    "dev-gold": "4537158c64ebb7094cda1828e9a5ffa78334567d",
    "test-ocr": "e49b7d7e2198e028334b71a2c2ab508011007016",
    "test-gold": "7fb95f1163ebad9b9da66882ec33d2b5372c2a60",
}


def read_rows(folder, split, kind, fetch):
    key = f"{split}-{kind}"
    path = folder / (key + ".jsonl")
    if fetch and not path.exists():
        with urllib.request.urlopen(f"{URL}/{kind}/{split}.jsonl", timeout=20) as response:
            raw = response.read(300_001)
    else:
        raw = path.read_bytes()
    if hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest() != BLOBS[key]:
        raise ValueError(f"Unexpected Git blob for {key}")
    if not path.exists():
        folder.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as stream:
            stream.write(raw)
    rows = [json.loads(line) for line in raw.splitlines()]
    indexed = {row["id"]: row for row in rows}
    if len(rows) != 100 or len(indexed) != 100:
        raise ValueError("Unexpected split size or duplicate receipt")
    return indexed


def metrics(rows):
    accepted = [r for r in rows if r["status"] == "accept"]
    scored = [r for r in accepted if r["expected"] is not None]
    exact = sum(r["total_idr"] == r["expected"] for r in scored)
    return {
        "receipts": len(rows),
        "labeled": sum(r["expected"] is not None for r in rows),
        "exact_accepted": exact,
        "wrong_accepted": len(scored) - exact,
        "unverified_accepted": len(accepted) - len(scored),
        "review": len(rows) - len(accepted),
        "review_rate": (len(rows) - len(accepted)) / len(rows),
        "fallback_accepts": sum(r["reason"] == "payment_confirmed_fallback" for r in rows),
        "median_cpu_us": statistics.median(r["cpu_ns"] for r in rows) / 1000,
    }


def run(folder, split, output, fetch=False):
    ocr = read_rows(folder, split, "ocr", fetch)
    refs = read_rows(folder, split, "gold", fetch)
    if refs.keys() != ocr.keys():
        raise ValueError("Receipt IDs differ")
    ids = sorted(ocr)[:32 if split == "test" else 100]
    output.mkdir(parents=True, exist_ok=False)
    summary = {"split": split, "ids": ids, "revision": REV,
               "policy_sha256": hashlib.sha256((ROOT / "src/pagebound/receipt.py").read_bytes()).hexdigest()}
    groups = {"baseline": [], "guarded": []}
    for i, rid in enumerate(ids):
        ref = refs[rid]
        args = (ocr[rid]["boxes"], ref["width"], ref["height"])
        # Alternate order to distribute warm-up effects. One timed decision per arm.
        for name in list(groups)[::1 if i % 2 == 0 else -1]:
            start = time.process_time_ns()
            result = decide(*args, guarded=name == "guarded")
            elapsed = time.process_time_ns() - start
            groups[name].append(dict(id=rid, cpu_ns=elapsed, **result))
    # Only the guarded policy can stage rows. No reference fields in the export.
    with (output / "staged.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("receipt_id", "total_idr"))
        for row in groups["guarded"]:
            if row["status"] == "accept":
                writer.writerow((row["id"], row["total_idr"]))
    for name, rows in groups.items():
        for row in rows:
            row["expected"] = refs[row["id"]]["gold"]["total"]
        summary[name] = metrics(rows)
        (output / (name + ".json")).write_text(json.dumps(rows, indent=2) + "\n")
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("split", choices=["dev", "test"])
    cli.add_argument("output", type=Path)
    cli.add_argument("--cache", type=Path, default=ROOT / "outputs/cord")
    cli.add_argument("--fetch", action="store_true", help="Fetch only missing pinned JSONL files")
    args = cli.parse_args()
    report = run(args.cache, args.split, args.output, args.fetch)
    print(json.dumps({k: v for k, v in report.items() if k != "ids"}, indent=2))
