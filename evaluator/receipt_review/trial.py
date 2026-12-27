"""Prepare complementary offline receipt reviews and score a pair of exports."""

import argparse
from base64 import b64encode
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from pagebound.identity import digest, file_digest
from . import local_audit, review_batch

PLAN = Path(__file__).with_suffix(".json")
TEMPLATE = Path(__file__).with_suffix(".html")
PLAN_SHA256 = "58428cc5a287873ed8afffd07c9a80fa30c56bf814e37a958ff68384f39a61bb"


def plan():
    raw = PLAN.read_bytes()
    if sha256(raw).hexdigest() != PLAN_SHA256:
        raise ValueError("Trial fixture changed")
    return json.loads(raw)


def assisted(arm, index):
    return index % 2 == (1 if arm == "A" else 0)


def packet(rows, arm):
    """Only the assisted half receives crops and proposals. Neither receives gold."""
    cards = []
    for index, row in enumerate(rows):
        card = dict(token=digest([row["token"], arm]), image=row["image"])
        if assisted(arm, index):
            card.update(proposal=row["proposal"], crops=row["crops"])
        cards.append(card)
    return dict(arm=arm, cards=cards)


def image(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("Image changed during trial preparation")
    return "data:image/png;base64," + b64encode(data).decode("ascii")


def retained(output, *, pictures=False):
    """Recheck the original pixels and ordered evidence before accepting exports."""
    rows = []
    protocol = digest([PLAN_SHA256, file_digest(TEMPLATE), file_digest(__file__)])
    for case in plan()["cases"]:
        folder = output / case["id"]
        source = folder.with_suffix(".png")
        key, evidence = local_audit.verify(folder, source)
        token = digest([protocol, case["id"], key])
        row = dict(token=token, evidence_sha256=key, source_sha256=evidence["source_sha256"],
                   proposal=evidence["proposal_cents"], reference=case["reference_cents"])
        if pictures:
            row["image"] = image(source, evidence["source_sha256"])
            row["crops"] = [image(folder / c["file"], c["sha256"]) for c in evidence["crops"]]
        rows.append(row)
    if len({row["source_sha256"] for row in rows}) != len(rows):
        raise ValueError("Duplicate receipt image")
    return rows


def render(rows, arm):
    template = TEMPLATE.read_text(encoding="utf-8")
    payload = json.dumps(packet(rows, arm), allow_nan=False).replace("<", "\\u003c")
    return template.replace("{{packet}}", payload)


def build(output, model=review_batch.MODEL, font_path=review_batch.FONT):
    from PIL import ImageFont

    if file_digest(font_path) != review_batch.FONT_SHA256:
        raise ValueError("Fixture font changed")
    fixture = plan()
    font = ImageFont.truetype(str(font_path), fixture["font_size"])
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    for case in fixture["cases"]:
        source = output / (case["id"] + ".png")
        # Use only layout and text to render. The OCR worker receives the PNG.
        review_batch.render_case(dict(rows=case["rows"], reference_row=None),
                                 fixture["canvas"], font, source)
        local_audit.prepare(source, model, output / case["id"])
    rows = retained(output, pictures=True)
    for arm in ("A", "B"):
        (output / f"review-{arm}.html").write_text(render(rows, arm), encoding="utf-8")
    return queue_report(rows)


def queue_report(rows):
    counts = Counter(review_batch.outcome(r["proposal"], r["reference"]) for r in rows)
    return dict(fixture_sha256=PLAN_SHA256, receipts=len(rows), queue_proposals=dict(counts))


def validate(rows, response):
    if (not isinstance(response, dict) or set(response) != {"arm", "answers"}
            or response["arm"] not in ("A", "B") or not isinstance(response["answers"], list)
            or len(response["answers"]) != len(rows)):
        raise ValueError("Expected one complete trial")
    for expected, answer in zip(rows, response["answers"], strict=True):
        if (not isinstance(answer, dict) or set(answer) != {"token", "cents", "elapsed_ms"}
                or answer["token"] != digest([expected["token"], response["arm"]])):
            raise ValueError("Answer does not match the ordered evidence")
        cents, elapsed = answer["cents"], answer["elapsed_ms"]
        if cents is not None and not local_audit._positive_cents(cents):
            raise ValueError("Invalid total")
        if type(elapsed) is not int or elapsed < 0:
            raise ValueError("Invalid elapsed time")


def score(rows, responses, *, operator=False):
    """Pair by verified evidence. Declaring operator input is an explicit opt-in."""
    by_arm = {}
    for response in responses:
        validate(rows, response)
        if response["arm"] in by_arm:
            raise ValueError("Duplicate arm")
        by_arm[response["arm"]] = response["answers"]
    if set(by_arm) != {"A", "B"}:
        raise ValueError("Both arms required")
    result = queue_report(rows)
    result["execution_mode"] = "operator_reported" if operator else "scripted_check"
    records, transitions = [], Counter()
    for index, row in enumerate(rows):
        record = dict(row)
        for arm, answers in by_arm.items():
            name = "assisted" if assisted(arm, index) else "image_only"
            record[name] = answers[index]["cents"]
            if operator:
                record[name + "_ms"] = answers[index]["elapsed_ms"]
        before, after = (review_batch.outcome(record[k], row["reference"])
                         for k in ("image_only", "assisted"))
        transitions[f"{before} -> {after}"] += 1
        records.append(record)
    for name in ("image_only", "assisted"):
        counts = Counter(review_batch.outcome(r[name], r["reference"]) for r in records)
        result[name] = dict(reviewed=len(records), exact=counts["exact"], wrong=counts["wrong"],
                            rejected_known=counts["missing"], rejected_unknown=counts["unknown_abstained"],
                            entered_unknown=counts["unknown_proposed"])
        if operator:
            result[name]["median_visible_ms"] = median(r[name + "_ms"] for r in records)
    changed = [r for r in records if r["proposal"] is not None and r["assisted"] is not None
               and r["proposal"] != r["assisted"]]
    result["assisted"].update(
        replaced=len(changed),
        corrected_to_reference=sum(r["assisted"] == r["reference"] for r in changed),
        replaced_correct=sum(r["proposal"] == r["reference"] for r in changed),
        filled_missing=sum(r["proposal"] is None and r["assisted"] is not None for r in records))
    return dict(result, image_to_assisted=dict(transitions), rows=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("build")
    prepare.add_argument("output", type=Path)
    prepare.add_argument("--font", type=Path, default=review_batch.FONT)
    prepare.add_argument("--model", type=Path, default=review_batch.MODEL)
    grade = commands.add_parser("score")
    grade.add_argument("output", type=Path)
    grade.add_argument("exports", type=Path, nargs=2)
    grade.add_argument("--operator", action="store_true",
                       help="Report visible times only for two actual independent reviewers")
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.output, args.model, args.font)
    else:
        responses = [local_audit._load_manifest(path) for path in args.exports]
        result = score(retained(args.output), responses, operator=args.operator)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
