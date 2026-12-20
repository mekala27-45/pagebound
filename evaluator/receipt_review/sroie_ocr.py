"""Replay one fixed word stream per SROIE receipt through both candidate rules."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from . import sroie

HERE = Path(__file__).parent
PLAN = HERE / "sroie_ocr.json"
ARTIFACT = sroie.ROOT / "artifacts/receipt-review/2026-12-18-words.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def label(word):
    return " ".join(word.upper().split()).rstrip(": ")


def project(tsv):
    words, boxes, tokens = [], [], []
    for row in csv.DictReader(tsv.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
        word = row["text"].strip()
        if row["level"] != "5" or not word:
            continue
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        words.append(word)
        boxes.append([x, y, x + w, y + h])
        amount = sroie.cents(word)
        if label(word) in sroie.LABELS:
            tokens.append(label(word))
        elif amount:
            tokens.append(f"{amount // 100}.{amount % 100:02d}")
        else:
            tokens.append("?")
    if sroie.predict(tokens, boxes) != sroie.predict(words, boxes):
        raise ValueError("Projection changed a prediction")
    return [tokens, boxes]


def reasons(row, words, boxes):
    """Explain missing candidates without using the reference total."""
    missing = [k for k in ("next_box", "same_row") if row[k] == "missing"]
    if not missing:
        return {}
    if row["label"] != "unique_label":
        return dict.fromkeys(missing, row["label"])
    i = next(i for i, word in enumerate(words) if label(word) in sroie.LABELS)
    counts = {"next_box": int(i + 1 < len(words)),
              "same_row": sum(sroie._same_row(boxes[i], box) for box in boxes)}
    return {k: "amount_parse" if counts[k] == 1 else "layout" for k in missing}


def verify_ids(plan, base, train, test):
    ids, _ = sroie.select(train, test, base["supplementary"], 40)
    diagnostic = plan["diagnostic"]
    if (ids[:32] != base["ids"] or ids[32:] != plan["holdout"]
            or len(diagnostic) != 4 or len(set(diagnostic)) != 4
            or not set(diagnostic) <= set(ids[:32])):
        raise ValueError("Split changed")
    return diagnostic + ids[32:]


def capture(cache, ids, plan):
    import os
    import subprocess

    engine = Path(plan["engine"])
    model = Path(plan["model"])
    if digest(engine) != plan["engine_sha256"] or digest(model) != plan["model_sha256"]:
        raise ValueError("Engine or language model changed")
    for key in ids:
        if digest(cache / f"{key}.jpg") != plan["images"][key]["sha256"]:
            raise ValueError(f"Image mismatch: {key}")
    records = {}
    for key in ids:
        target = cache / f"{key}.tsv"
        if target.exists():
            raise FileExistsError(target)
        raw = subprocess.check_output(
            [str(engine), str(cache / f"{key}.jpg"), "stdout", "--tessdata-dir",
             str(model.parent), "-l", "eng", "--psm", "6", "tsv"],
            env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=30)
        with target.open("xb") as out:
            out.write(raw)
        records[key] = {"tsv_sha256": sha256(raw).hexdigest(), "stream": project(raw.decode())}
    return {"plan_sha256": digest(PLAN), "records": records}


def compare(test, ids, records):
    data = {}
    for key in ids:
        words, boxes = records[key]["stream"]
        data[key] = dict(words=words, bboxes=boxes, entities=test[key]["entities"])
    result = sroie.evaluate(data, ids)
    counts = {"next_box": Counter(), "same_row": Counter()}
    for row in result["rows"]:
        row["stops"] = reasons(row, *records[row["id"]]["stream"])
        for arm, reason in row["stops"].items():
            counts[arm][reason] += 1
    result["summary"]["stops"] = counts
    result["annotations"] = sroie.evaluate(test, ids)["summary"]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=sroie.ROOT / "outputs/sroie")
    parser.add_argument("--fetch", action="store_true", help="fetch annotation files")
    parser.add_argument("--capture", action="store_true", help="write streams without scoring")
    parser.add_argument("--artifact", type=Path, default=ARTIFACT)
    args = parser.parse_args()
    base = json.loads(sroie.PLAN.read_text())
    plan = json.loads(PLAN.read_text())
    if (digest(Path(sroie.__file__)) != plan["evaluator_sha256"]
            or digest(sroie.ROOT / "src/pagebound/receipt.py") != base["sha256"]["policy"]):
        raise ValueError("Candidate rules changed")
    train, test = (sroie.read(args.cache, base, s, args.fetch) for s in ("train", "test"))
    ids = verify_ids(plan, base, train, test)
    if args.capture:
        if args.artifact.exists():
            raise FileExistsError(args.artifact)
        artifact = capture(args.cache, ids, plan)
        with args.artifact.open("x") as out:
            print(json.dumps(artifact, separators=(",", ":")), file=out)
        return
    artifact = json.loads(args.artifact.read_text())
    if artifact["plan_sha256"] != digest(PLAN) or set(artifact["records"]) != set(ids):
        raise ValueError("Wrong replay artifact")
    report = {split: compare(test, plan[split], artifact["records"])
              for split in ("diagnostic", "holdout")}
    report["artifact_sha256"] = digest(args.artifact)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
