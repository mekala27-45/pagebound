"""Reread ambiguous receipt rows with a bounded, review-only OCR pass."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess

from . import context_ocr as first
from . import sroie, total_context
from .sroie_ocr import digest
from .word_groups import grouped_amount, row_parts, score
from pagebound.geometry import Affine

PROTOCOL = Path(__file__).with_name("ROW-RETRY.md")
ARCHIVE = first.FOLDER / "2026-12-19-row-retry.json"
LIMIT = 3


def anchors(words):
    return [i for i, word in enumerate(words) if word.upper().rstrip(":") == "TOTAL"]


def schedule(words, boxes, width, height):
    if (sroie.predict(words, boxes)[0] == "invalid_geometry"
            or any(x < 0 or y < 0 or r > width or b > height for x, y, r, b in boxes)):
        raise ValueError("Invalid page geometry")
    before = total_context.proposal(words, boxes)
    ids = anchors(words)
    if before is not None:
        return before, "first_pass", []
    if not ids or len(ids) > LIMIT:
        return None, "no_label" if not ids else "budget_exceeded", []
    jobs = []
    for i in ids:
        _, top, _, bottom = boxes[i]
        padding = (bottom - top + 1) // 2
        strip = [0, max(0, top - padding), width, min(height, bottom + padding)]
        jobs.append(dict(anchor=i, bounds=strip))
    return None, "retry", jobs


def classify(words, boxes):
    """Require the entire line to explain the anchor."""
    ids = anchors(words)
    if len(ids) != 1 or sroie.predict(words, boxes)[0] == "invalid_geometry":
        return "unreadable", None
    parts = row_parts([w.upper() for w in words], boxes, ids[0])
    if not parts or len(parts) != len(words):
        return "layout", None
    if total_context.auxiliary(parts):
        return "auxiliary", None
    value = grouped_amount(words, boxes)
    return ("price", value) if value else ("unreadable", None)


def inspect_line(anchor, bounds, line):
    if "error" in line:
        return dict(status=line["error"], cents=None, mapped=[])
    words, boxes = line["stream"]
    left, top, right, bottom = bounds
    if (sroie.predict(words, boxes)[0] == "invalid_geometry"
            or any(x < 0 or y < 0 or r > 2*(right-left) or b > 2*(bottom-top)
                   for x, y, r, b in boxes)):
        raise ValueError("Invalid strip geometry")
    to_page = Affine("line", "page", a=0.5, d=0.5, e=left, f=top)
    mapped = [to_page.point(b[:2]) + to_page.point(b[2:]) for b in boxes]
    status, value = classify(words, boxes)
    ids = anchors(words)
    if len(ids) == 1:
        x, y, r, b = mapped[ids[0]]
        if min(anchor[2], r) <= max(anchor[0], x) or min(anchor[3], b) <= max(anchor[1], y):
            status, value = "anchor_mismatch", None
    return dict(status=status, cents=value, mapped=mapped)


def decide(readings):
    prices = [r["cents"] for r in readings if r["status"] == "price"]
    if len(prices) > 1:
        return None, "competing_totals"
    if any(r["status"] not in ("price", "auxiliary") for r in readings):
        return None, "incomplete_evidence"
    return (prices[0], "retry_proposal") if prices else (None, "no_final_total")


def png_crop(image, bounds):
    """Use displayable RGB pixels for CMYK JPEGs, which PNG cannot encode."""
    crop = image.crop(bounds)
    if crop.mode == "CMYK":
        with crop:
            return crop.convert("RGB")
    return crop


def recognize(image, bounds, plan):
    from PIL import Image

    with png_crop(image, bounds) as strip, BytesIO() as buf:
        with strip.resize((2 * strip.width, 2 * strip.height), Image.Resampling.BICUBIC) as scaled:
            scaled.save(buf, format="PNG")
        png = buf.getvalue()
    line = dict(png_sha256=sha256(png).hexdigest())
    try:
        raw = subprocess.check_output(
            [plan["engine"], "stdin", "stdout", "--tessdata-dir",
             str(Path(plan["model"]).parent), "-l", "eng", "--psm", "7", "tsv"],
            input=png, env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=30)
    except subprocess.TimeoutExpired:
        return dict(line, error="timeout")
    except subprocess.CalledProcessError:
        return dict(line, error="ocr_error")
    words, boxes = [], []
    for row in csv.DictReader(raw.decode().splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] != "5" or not row["text"].strip():
            continue
        x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
        words.append(row["text"].strip())
        boxes.append([x, y, x + w, y + h])
    masked = [first.mask(w) for w in words]
    if classify(words, boxes) != classify(masked, boxes) or anchors(words) != anchors(masked):
        raise ValueError("Masking changed a row decision")
    return dict(line, tsv_sha256=sha256(raw).hexdigest(), stream=[masked, boxes])


def inputs():
    raw = first.STREAMS.read_bytes()
    if sha256(raw).hexdigest() != first.STREAMS_SHA256:
        raise ValueError("Unexpected first pass")
    archive = json.loads(raw)
    plan = json.loads(first.PLAN.read_bytes())
    if digest(first.PLAN) != archive["plan_sha256"] or archive["records"].keys() != plan["images"].keys():
        raise ValueError("Unexpected image plan")
    for path, expected in plan["sources"].items():
        if digest(sroie.ROOT / path) != expected:
            raise ValueError(f"Source changed: {path}")
    return plan, archive["records"]


def binding():
    return dict(protocol=digest(PROTOCOL), first_pass=first.STREAMS_SHA256,
                projection=digest(Path(first.__file__)), pipeline=digest(Path(__file__)))


def capture(cache):
    from PIL import Image, __version__

    plan, records = inputs()
    for name in ("engine", "model"):
        if digest(Path(plan[name])) != plan[f"{name}_sha256"]:
            raise ValueError(f"Changed {name}")
    images = {}
    for key, spec in plan["images"].items():
        raw = (cache / f"{key}.jpg").read_bytes()
        if sha256(raw).hexdigest() != spec["sha256"]:
            raise ValueError(f"Changed image: {key}")
        images[key] = raw
    pages = {}
    for key, raw in images.items():
        with Image.open(BytesIO(raw)) as image:
            _, _, jobs = schedule(*records[key]["stream"], *image.size)
            lines = [dict(job, **recognize(image, job["bounds"], plan)) for job in jobs]
            pages[key] = dict(size=list(image.size), lines=lines)
    return dict(binding=binding(), pillow=__version__, pages=pages)


def analyze(archive):
    _, records = inputs()
    if archive["binding"] != binding() or archive["pages"].keys() != records.keys():
        raise ValueError("Wrong retry archive")
    results = {}
    for key, page in archive["pages"].items():
        words, boxes = records[key]["stream"]
        before, reason, jobs = schedule(words, boxes, *page["size"])
        readings = []
        for job, line in zip(jobs, page["lines"], strict=True):
            if any(line[k] != v for k, v in job.items()):
                raise ValueError("Retry order or region changed")
            readings.append(inspect_line(boxes[job["anchor"]], job["bounds"], line))
        after, reason = decide(readings) if jobs else (before, reason)
        results[key] = dict(before=before, after=after, reason=reason, readings=readings)
    return results


def report(archive):
    results = analyze(archive)
    references = first.select(json.loads(first.PLAN.read_bytes()))
    pairs = Counter()
    calls = pixels = 0
    for key, result in results.items():
        a, b = (score(result[arm], references[key]) for arm in ("before", "after"))
        pairs[f"{a}->{b}"] += 1
        result["reference_cents"] = references[key]
        result["lines"] = [r["status"] for r in result.pop("readings")]
        for line in archive["pages"][key]["lines"]:
            x, y, r, bottom = line["bounds"]
            pixels += 4 * (r - x) * (bottom - y)
            calls += 1
    return dict(training=results, pairs=pairs, extra_calls=calls, extra_pixels=pixels,
                unknown_gold=sum(v is None for v in references.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, metavar="JPEG_DIR")
    parser.add_argument("--archive", type=Path, default=ARCHIVE)
    args = parser.parse_args()
    if args.capture:
        if args.archive.exists():
            raise FileExistsError(args.archive)
        archive = capture(args.capture)
        with args.archive.open("x") as out:
            print(json.dumps(archive, indent=2), file=out)
        return
    result = report(json.loads(args.archive.read_bytes()))
    result["archive_sha256"] = digest(args.archive)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
