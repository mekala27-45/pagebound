"""Build an offline review desk from the frozen replay or one local receipt."""
import argparse
from base64 import b64encode
from contextlib import contextmanager
import csv
from hashlib import sha256
from html import escape
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess

from . import row_retry as retry
from . import context_ocr as first
from .word_groups import row_parts

ARCHIVE_SHA256 = "0f0b6179172c37147bc22f7f50fc702fb0b4eca5d659c8ec4f5ff8d7715e299c"
TEMPLATE = Path(__file__).with_name("review_desk.html")
MESSAGES = {
    "layout": "Word boxes overlap or fall outside the label row.",
    "unreadable": "The line lacks a complete, readable label and price.",
    "auxiliary": "A complete tax, subtotal or quantity row is excluded.",
    "price": "A complete price row. Check it against the original.",
    "anchor_mismatch": "The second label missed its original position.",
    "timeout": "The line exceeded its time limit.",
    "ocr_error": "The line could not be read.",
    "no_label": "No total label found.",
    "budget_exceeded": "More than three labels. No subset was selected.",
    "no_final_total": "Only auxiliary rows were found.",
    "incomplete_evidence": "At least one row is unresolved.",
    "competing_totals": "Several final rows compete, even if the amounts agree.",
    "first_pass": "The first pass proposed a total. No retry needed.",
    "retry_proposal": "One complete final row remained after retry.",
}


def archived():
    raw = retry.ARCHIVE.read_bytes()
    if sha256(raw).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Unexpected retry archive")
    archive = json.loads(raw)
    results = retry.analyze(archive)
    plan, records = retry.inputs()
    for key, page in archive["pages"].items():
        yield key, plan["images"][key]["sha256"], records[key]["stream"], page, results[key]


@contextmanager
def png_pixels(image):
    """Adapt local CMYK JPEG pixels for PNG output without changing the replay."""
    if image.mode == "CMYK":
        with image.convert("RGB") as rgb:
            # Pillow 13.0 can copy the CMYK profile onto the new RGB pixels.
            rgb.info.pop("icc_profile", None)
            yield rgb
    else:
        yield image


def local(path, model):
    from PIL import Image

    engine = shutil.which("tesseract")
    if not engine or model.name != "eng.traineddata" or not model.is_file():
        raise ValueError("Provide Tesseract on PATH and an English eng.traineddata file")
    if path.stat().st_size > 12_000_000:
        raise ValueError("Image exceeds 12 MB")
    raw = path.read_bytes()
    with Image.open(BytesIO(raw), formats=("JPEG", "PNG")) as image:
        if image.width * image.height > 12_000_000 or max(image.size) > 8192:
            raise ValueError("Image exceeds the local pixel budget")
        if image.getexif().get(274, 1) != 1:
            raise ValueError("Rotate the image upright and remove its orientation tag first")
        plan = dict(engine=engine, model=str(model))
        tsv = subprocess.check_output(
            [engine, "stdin", "stdout", "--tessdata-dir", str(model.parent),
             "-l", "eng", "--psm", "6", "tsv"], input=raw,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"}, timeout=30)
        words, boxes = [], []
        for row in csv.DictReader(tsv.decode().splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE):
            if row["level"] != "5" or not row["text"].strip():
                continue
            x, y, w, h = (int(row[k]) for k in ("left", "top", "width", "height"))
            words.append(row["text"].strip())
            boxes.append([x, y, x+w, y+h])
        tokens = first.project(words, boxes)
        if retry.anchors(tokens) != retry.anchors(words):
            raise ValueError("Projection changed anchors")
        before, reason, jobs = retry.schedule(tokens, boxes, *image.size)
        with png_pixels(image) as pixels:
            lines = [dict(j, **retry.recognize(pixels, j["bounds"], plan)) for j in jobs]
        readings = [retry.inspect_line(boxes[j["anchor"]], j["bounds"], j) for j in lines]
        after, reason = retry.decide(readings) if jobs else (before, reason)
        page = dict(size=image.size, lines=lines)
        result = dict(before=before, after=after, reason=reason, readings=readings)
        return "Local receipt", sha256(raw).hexdigest(), [tokens, boxes], page, result


def rect(box, kind, index=-1):
    x, y, r, b = box
    return (f'<rect class="{kind}" data-i="{index}" x="{x}" y="{y}" '
            f'width="{r-x}" height="{b-y}"/>')


def chips(tokens):
    if not tokens:
        return '<i>No readable row</i>'
    return " ".join('<span class="mask">•••</span>' if t == "?" else
                    f'<span>{escape(t)}</span>' for t in tokens)


def ticket(key, fingerprint, stream, page, result, *, source_png=None):
    words, boxes = stream
    w, h = page["size"]
    ids = retry.anchors(words)
    marks = [rect(b, "anchor" if i in ids else "word") for i, b in enumerate(boxes)]
    cards = []
    for i, (line, reading) in enumerate(zip(page["lines"], result["readings"], strict=True)):
        marks.append(rect(line["bounds"], "strip", i))
        marks.extend(rect(b, "mapped", i) for b in reading["mapped"])
        original = row_parts(words, boxes, line["anchor"])
        new = line["stream"][0] if "stream" in line else []
        top, bottom = line["bounds"][1::2]
        cards.append(f"""<button class="line" data-i="{i}" aria-pressed="false">
          <b>Row {i+1} <small>y {top}–{bottom} px</small></b>
          <em>Page</em><div>{chips(original)}</div>
          <em>Retry</em><div>{chips(new)}</div>
          <p>{MESSAGES[reading['status']]}</p></button>""")
    cents = result["after"]
    state = "Check source" if cents is None else f"Proposed {cents // 100}.{cents % 100:02d}"
    if not cards:
        for i in ids:
            cards.append(f'<div class="line"><em>Page</em><div>{chips(row_parts(words, boxes, i))}</div></div>')
    context = ""
    if source_png is not None:
        encoded = b64encode(source_png).decode("ascii")
        context = f"""<details open><summary>Full receipt · private</summary>
        <p>Check the full receipt for a different amount due before approving.</p>
        <img alt="Full receipt before cropping" style="max-width:100%;height:auto"
             src="data:image/png;base64,{encoded}"></details>"""
    return f"""<article hidden>
    <section class="paper"><div class="tag">Source geometry · {w} × {h} px</div>
    <svg viewBox="0 0 {w} {h}" role="img" aria-label="Masked word boxes and active retry strip">
    {''.join(marks)}</svg><div class="legend"><b>■</b> Total label <strong>■</strong> Retry region</div></section>
    <section class="detail"><div class="tag">{escape(key)} · {len(words)} words</div>
    <h2>{state}</h2><p>{MESSAGES[result['reason']]}</p>
    {context}{''.join(cards)}<details><summary>Evidence identity</summary>
    <p>Source SHA-256</p><code>{fingerprint}</code>
    {''.join(f'<p>Row {i+1} crop SHA-256</p><code>{line["png_sha256"]}</code>' for i,line in enumerate(page["lines"]))}
    </details></section></article>"""


def render(cases, *, demo, source_png=None):
    cases = sorted(cases, key=lambda c: (c[-1]["after"] is not None, c[0]))
    if source_png is not None and (demo or len(cases) != 1):
        raise ValueError("Full context requires a single local receipt")
    buttons = []
    count = 0
    for i, (key, _, _, page, result) in enumerate(cases):
        pending = result["after"] is None
        count += pending
        badge = "Review" if pending else "Proposed"
        calls = len(page["lines"])
        buttons.append(f'<button class="case" data-open="{i}" data-pending="{int(pending)}">'
                       f'{escape(key)}<small>{badge} · {calls} {"retry" if calls == 1 else "retries"}</small></button>')
    source = ("Huang et al. · ICDAR 2019 SROIE via jsdnrs · "
              '<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> · '
              "Selected training JPEGs, masked OCR replay." if demo else "Local image · fresh OCR.")
    template = TEMPLATE.read_text(encoding="utf-8").replace(
        "{{image_policy}}", "img-src data:; " if source_png is not None else "")
    return template.replace("{{source}}", source).replace(
        "{{counts}}", f"{count} unresolved / {len(cases)} receipts").replace(
        "{{buttons}}", "".join(buttons)).replace("{{cases}}", "".join(ticket(*c, source_png=source_png) for c in cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", type=Path)
    parser.add_argument("--model", type=Path,
                        default=Path("/usr/share/tesseract-ocr/5/tessdata/eng.traineddata"))
    args = parser.parse_args()
    cases = [local(args.image, args.model)] if args.image else archived()
    print(render(cases, demo=args.image is None))


if __name__ == "__main__":
    main()
