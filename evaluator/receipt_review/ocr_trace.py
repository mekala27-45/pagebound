"""Inspect the archived SROIE word boxes offline, without reference totals."""
import json
from hashlib import sha256
from html import escape
from pathlib import Path

from . import sroie, sroie_ocr

WORDS_SHA256 = "a81c35abe3fc25a029389e13e3cf656445790fc51a75f2b8178609bf40ad8bee"


def amount(value):
    return f"{value // 100}.{value % 100:02d}"


def describe(words, boxes):
    state, adjacent, spatial = sroie.predict(words, boxes)
    if state == "invalid_geometry":
        raise ValueError("Invalid word boxes")
    if not words:
        return "<p>No OCR words. Neither rule can propose an amount.</p>"

    labels = [i for i, word in enumerate(words) if word in sroie.LABELS]

    def token(i):
        value = sroie.cents(words[i])
        text = words[i] if i in labels else amount(value) if value else "masked"
        return f"#{i} {escape(text)}"

    def rule(name, value, indices):
        result = "Propose " + amount(value) if value else "Abstain"
        evidence = " · ".join(map(token, indices)) or "No box"
        return f"<h3>{name}</h3><strong>{result}</strong><p>{evidence}</p>"

    right = []
    following = []
    if state == "unique_label":
        i, = labels
        following = [i + 1] if i + 1 < len(words) else []
        right = [j for j, box in enumerate(boxes) if sroie._same_row(boxes[i], box)]
        count = "1 box" if len(right) == 1 else f"{len(right)} boxes"
        notes = (f"<p>Label {token(i)}</p>"
                 + rule("Next box", adjacent, following)
                 + rule(f"Same row · {count} on the right", spatial, right))
    else:
        why = f"{len(labels)} total labels" if labels else "No total label"
        notes = f"<h3>{why}</h3><p>Both rules require exactly one total label.</p>"
        notes += "<p>" + " · ".join(map(token, labels)) + "</p>"

    width = max(b[2] for b in boxes)
    height = max(b[3] for b in boxes)
    marks = []
    for j, (x, y, end, bottom) in enumerate(boxes):
        kind = "label" if j in labels else "row" if j in right else "word"
        edge = ' stroke="#a14108" stroke-width="3"' if j in following else ""
        marks.append(f'<rect class="{kind}" x="{x}" y="{y}" width="{end-x}" '
                     f'height="{bottom-y}"{edge}><title>{token(j)}</title></rect>')
    return (f'<div class="trace"><svg viewBox="-4 -4 {width+8} {height+8}" '
            'role="img" aria-label="Word boxes in page coordinates">'
            + "".join(marks) + f"</svg><div>{notes}</div></div>")


def render():
    raw = sroie_ocr.ARTIFACT.read_bytes()
    if sha256(raw).hexdigest() != WORDS_SHA256:
        raise ValueError("Unexpected OCR archive")
    archive = json.loads(raw)
    plan = json.loads(sroie_ocr.PLAN.read_bytes())
    if archive["plan_sha256"] != sroie_ocr.digest(sroie_ocr.PLAN):
        raise ValueError("Unexpected capture plan")
    if (sroie_ocr.digest(Path(sroie.__file__)) != plan["evaluator_sha256"]
            or sroie_ocr.digest(sroie.ROOT / "src/pagebound/receipt.py")
            != json.loads(sroie.PLAN.read_bytes())["sha256"]["policy"]):
        raise ValueError("Candidate rules changed")

    sections = [HEADER]
    for split in ("diagnostic", "holdout"):
        sections.append(f"<h2>{split.title()} · {len(plan[split])}</h2>")
        shown = False
        for key in plan[split]:
            words, boxes = archive["records"][key]["stream"]
            labels = sum(word in sroie.LABELS for word in words)
            opened = " open" if labels == 1 and not shown else ""
            shown = shown or labels == 1
            status = "1 label" if labels == 1 else f"{labels} labels"
            sections.append(f'<details{opened}><summary>{escape(key)} · {len(words)} words · '
                            f'{status}</summary>{describe(words, boxes)}</details>')
    return "\n".join(sections) + """
<footer>Huang et al. · ICDAR 2019 SROIE, via jsdnrs ·
<a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.
Tesseract 5.5.0 word boxes from viewer images, with free text masked.</footer>
</main></body></html>"""


HEADER = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Receipt evidence | Pagebound</title>
<style>
body{font:16px/1.5 system-ui;color:#192d38;background:#f3f6f8;margin:0}
main{max-width:760px;margin:auto;padding:24px}h1{line-height:1.15;margin:12px 0}
h2{font-size:19px;margin:24px 0 10px}h3{font-size:16px;margin-bottom:4px}
details{margin:8px 0;padding:14px 18px;background:white;border:1px solid #ccd8de;border-radius:10px}
summary{cursor:pointer;font:600 15px/1.6 monospace}strong,.row{color:#006657;fill:#008372}
.trace{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin-top:18px}
svg{width:100%;height:335px}.word{fill:#d4dde3}.label{fill:#4544bd;color:#4544bd}
.next{color:#a14108}footer{font-size:14px;margin:28px 0;color:#425868}
@media(max-width:550px){.trace{display:block}main{padding:12px}svg{height:255px}}
</style><body><main>
<b>PAGEBOUND / OCR CAPTURE 18 DEC 2026</b><h1>Why did the total go to review?</h1>
<p>Explore the archived OCR. A rule needs one total label and a single readable
amount in the position it checks. A masked word still occupies a box.</p>
<p><b class="label">Total label</b> · <b class="next">Next box outline</b> ·
<b class="row">Same row, right of label</b></p>
<p>Box numbers start at zero in OCR order. Diagrams fit the detected words.
Proposals are for inspection only. No reference totals or export decisions.</p>"""


if __name__ == "__main__":
    print(render())
