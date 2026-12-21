"""Replay a frozen fictional receipt batch through the local audit workflow."""

import argparse
from collections import Counter
import json
from pathlib import Path
from time import perf_counter

from pagebound.identity import file_digest, digest
from . import local_audit

PLAN = Path(__file__).with_suffix(".json")
PLAN_SHA256 = "46823df727f96d93aa4b1e0a1807d52c9c8a588a9066212b371ad0de4fa692de"
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")
MODEL = Path("/usr/share/tesseract-ocr/5/tessdata/eng.traineddata")
FONT_SHA256 = "54bf827eb99404e8f430c330ad30f063334f637eba0109b6a18d4f566a8e9dd8"


def covers(required, crops):
    """Require every annotated line to fit entirely in at least one crop."""
    return bool(required) and all(
        any(left <= x and top <= y and right >= r and bottom >= b
            for left, top, right, bottom in crops)
        for x, y, r, b in required
    )


def outcome(value, reference):
    if reference is None:
        return "unknown_abstained" if value is None else "unknown_proposed"
    if value is None:
        return "missing"
    return "exact" if value == reference else "wrong"


def simulated_choice(reference, proposed, visible):
    """An oracle, not OCR or a human: use gold only if its line is retained."""
    if reference is None or not visible:
        return "reject", None
    if reference == proposed:
        return "approve", None
    return "correct", reference


def summarize(rows):
    methods = ("full_image_oracle", "queue_proposal", "crop_oracle_export")
    counts = {method: Counter(outcome(row[method], row["reference_cents"]) for row in rows)
              for method in methods}
    pairs = Counter(
        outcome(row["queue_proposal"], row["reference_cents"]) + " -> "
        + outcome(row["crop_oracle_export"], row["reference_cents"])
        for row in rows
    )
    return {
        "receipts": len(rows),
        "known_reference": sum(row["reference_cents"] is not None for row in rows),
        "complete_reference_in_crops": sum(row["reference_visible"] for row in rows),
        "outcomes": {method: dict(count) for method, count in counts.items()},
        "paired_transitions": dict(pairs),
        "queue_unresolved": sum(row["queue_proposal"] is None for row in rows),
        "scripted_review_actions": dict(Counter(row["action"] for row in rows)),
    }


def render_case(case, size, font, source):
    from PIL import Image, ImageDraw

    with Image.new("RGB", tuple(size), "white") as image:
        draw = ImageDraw.Draw(image)
        boxes = []
        for x, y, line in case["rows"]:
            box = draw.textbbox((x, y), line, font=font)
            if not (0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1]):
                raise ValueError("Fixture text lies outside image")
            boxes.append(box)
            draw.text((x, y), line, fill="black", font=font)
        image.save(source)
    if case["reference_row"] is None:
        return []
    return [boxes[i] for i in [case["reference_row"], *case.get("context_rows", [])]]


def run(output, model=MODEL, font_path=FONT):
    from PIL import ImageFont, __version__ as pillow_version

    if file_digest(PLAN) != PLAN_SHA256:
        raise ValueError("Frozen receipt batch changed")
    if file_digest(font_path) != FONT_SHA256:
        raise ValueError("Fixture font changed")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    font = ImageFont.truetype(str(font_path), plan["font_size"])
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    db = output / "review.sqlite"
    rows, timing = [], []
    for case in plan["cases"]:
        source = output / (case["id"] + ".png")
        desk = output / case["id"]
        required = render_case(case, plan["canvas"], font, source)
        start = perf_counter()
        # Only the image reaches the existing OCR pipeline. Gold is used afterward.
        evidence = local_audit.prepare(source, model, desk)
        prepare_seconds = perf_counter() - start
        visible = covers(required, [crop["bounds"] for crop in evidence["crops"]])
        proposed = evidence["proposal_cents"]
        reference = case["reference_cents"]
        action, cents = simulated_choice(reference, proposed, visible)
        start = perf_counter()
        decision = local_audit.record(desk, source, db, action, cents, "fixture",
                                      mode="test_assisted")
        if local_audit.record(desk, source, db, action, cents, "fixture",
                              mode="test_assisted") != decision:
            raise RuntimeError("Retry changed decision")
        exported = local_audit.audit(desk, source, db)
        if exported["decision"] != decision:
            raise RuntimeError("Audit export changed decision")
        timing.append(dict(id=case["id"], prepare_seconds=prepare_seconds,
                           record_retry_export_seconds=perf_counter() - start))
        rows.append(dict(id=case["id"], reference_cents=reference,
                         full_image_oracle=reference, queue_proposal=proposed,
                         crop_oracle_export=exported["decision"]["accepted_cents"],
                         reference_visible=visible, reason=evidence["reason"],
                         action=action, crop_count=len(evidence["crops"]),
                         source_sha256=evidence["source_sha256"],
                         ocr_plan_sha256=evidence["plan_sha256"],
                         evidence_sha256=digest(exported["evidence"])))
    report = dict(schema_version=1, execution_mode="test_assisted",
                  batch_sha256=PLAN_SHA256, font_sha256=FONT_SHA256,
                  pillow_version=pillow_version, replay_sha256=file_digest(__file__),
                  summary=summarize(rows), rows=rows,
                  ocr_plan=evidence["plan"])
    (output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    (output / "script-timing.json").write_text(json.dumps(timing, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--font", type=Path, default=FONT)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.model, args.font)["summary"], indent=2))


if __name__ == "__main__":
    main()
