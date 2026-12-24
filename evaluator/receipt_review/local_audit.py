"""Local receipt review: retain evidence, record decisions, export audit records."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess

from pagebound.identity import canonical, digest, file_digest, require_digest
from . import context_ocr, review_desk, row_retry, sroie, total_context, word_groups
from pagebound import geometry


def prepare(source, model, output, *, include_source=False):
    """Keep the original pixels locally; never include an automatic decision."""
    from PIL import Image

    source, model, output = map(Path, (source, model, output))
    if output.exists():
        raise FileExistsError(output)
    if source.stat().st_size > 12_000_000:
        raise ValueError("Image exceeds 12 MB")
    raw = source.read_bytes()
    engine = shutil.which("tesseract")
    if not engine:
        raise ValueError("Provide Tesseract on PATH")
    model_sha, engine_sha = file_digest(model), file_digest(engine)
    version = subprocess.check_output([engine, "--version"], timeout=5).decode().splitlines()[0]
    case = review_desk.local(source, model)
    _, source_sha, stream, page, result = case
    if (sha256(raw).hexdigest() != source_sha or file_digest(model) != model_sha
            or file_digest(engine) != engine_sha):
        raise ValueError("Source or OCR inputs changed during preparation")
    words, boxes = stream
    width, height = page["size"]
    bounds = [line["bounds"] for line in page["lines"]]
    if not bounds:
        for i in row_retry.anchors(words):
            _, top, _, bottom = boxes[i]
            pad = (bottom - top + 1) // 2
            bounds.append([0, max(0, top - pad), width, min(height, bottom + pad)])
    # When no label is legible, the operator needs the full receipt.
    if not bounds or len(bounds) > row_retry.LIMIT:
        bounds = [[0, 0, width, height]]
    plan = {
        "engine_sha256": engine_sha, "model_sha256": model_sha,
        "engine_version": version, "language": "eng", "page_psm": 6,
        "row_psm": 7, "row_scale": 2, "row_limit": row_retry.LIMIT,
        "policy_files": {
            Path(module.__file__).name: file_digest(module.__file__)
            for module in (context_ocr, review_desk, row_retry, sroie,
                           total_context, word_groups, geometry)
        },
    }
    plan["policy_files"]["local_audit.py"] = file_digest(__file__)
    with Image.open(BytesIO(raw), formats=("JPEG", "PNG")) as image:
        if image.size != (width, height):
            raise ValueError("Source dimensions changed")
        for left, top, right, bottom in bounds:
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                raise ValueError("Evidence bounds outside source")
        raster_sha = digest({"size": [width, height], "mode": image.mode,
                             "pixels_sha256": sha256(image.tobytes()).hexdigest()})
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
        crops = []
        for i, rect in enumerate(bounds, 1):
            name = f"crop-{i}.png"
            with image.crop(rect) as crop, review_desk.png_pixels(crop) as pixels:
                pixels.save(output / name)
            crops.append({"file": name, "bounds": rect, "sha256": file_digest(output / name)})
        source_png = None
        if include_source:
            # Retain visible context without copying camera metadata or file paths.
            buffer = BytesIO()
            with image.convert("RGBA") as pixels:
                pixels.info.clear()
                pixels.save(buffer, format="PNG")
            source_png = buffer.getvalue()
    report = output / "review.html"
    html = review_desk.render([case], demo=False, source_png=source_png)
    report.write_text(html, encoding="utf-8")
    manifest = {
        "schema_version": 1, "source_sha256": source_sha, "size": [width, height],
        "raster_sha256": raster_sha, "plan": plan, "plan_sha256": digest(plan),
        "extraction_sha256": digest(case), "proposal_cents": result["after"],
        "reason": result["reason"], "crops": crops, "report_sha256": file_digest(report),
    }
    (output / "evidence.json").write_bytes(canonical(manifest) + b"\n")
    return manifest


def _load_manifest(path):
    def unique_fields(pairs):
        fields = dict(pairs)
        if len(fields) != len(pairs):
            raise ValueError("Duplicate JSON field in receipt manifest")
        return fields

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)


def verify(directory, source):
    """Return the evidence identity only for the exact retained source and crops."""
    directory = Path(directory)
    manifest = _load_manifest(directory / "evidence.json")
    version = manifest.get("schema_version") if isinstance(manifest, dict) else None
    if type(version) is not int or version != 1:
        raise ValueError("Unknown evidence schema")
    if digest(manifest["plan"]) != require_digest(manifest["plan_sha256"]):
        raise ValueError("OCR plan changed")
    require_digest(manifest["raster_sha256"])
    require_digest(manifest["extraction_sha256"])
    if file_digest(source) != require_digest(manifest["source_sha256"]):
        raise ValueError("Source no longer matches evidence")
    if file_digest(directory / "review.html") != require_digest(manifest["report_sha256"]):
        raise ValueError("Review report changed")
    size = manifest.get("size")
    if (not isinstance(size, list) or len(size) != 2
            or any(type(value) is not int or value <= 0 for value in size)):
        raise ValueError("Invalid raster dimensions")
    width, height = size
    crops = manifest.get("crops")
    if not isinstance(crops, list) or not 1 <= len(crops) <= row_retry.LIMIT:
        raise ValueError("Invalid crop count")
    for i, crop in enumerate(crops, 1):
        bounds = crop.get("bounds") if isinstance(crop, dict) else None
        if (not isinstance(bounds, list) or len(bounds) != 4
                or any(type(value) is not int for value in bounds)):
            raise ValueError("Invalid crop bounds")
        left, top, right, bottom = bounds
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Invalid crop bounds")
        name = f"crop-{i}.png"
        if crop["file"] != name or file_digest(directory / name) != require_digest(crop["sha256"]):
            raise ValueError("Crop no longer matches evidence")
    return digest(manifest), manifest


def _positive_cents(value):
    return type(value) is int and 0 < value <= 999_999_999_999


def _decision(key, evidence, action, cents, reviewer, mode):
    proposed = evidence["proposal_cents"]
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 120:
        raise ValueError("Provide a reviewer label")
    if mode not in ("operator_assisted", "test_assisted"):
        raise ValueError("Unknown execution mode")
    if action == "approve":
        if not _positive_cents(proposed) or cents is not None:
            raise ValueError("Approve requires an existing proposal and no replacement")
        cents = proposed
    elif action == "correct":
        if not _positive_cents(cents) or cents == proposed:
            raise ValueError("Correct requires a different positive total in cents")
    elif action != "reject" or cents is not None:
        raise ValueError("Reject cannot carry a total")
    return dict(evidence_sha256=key, source_sha256=evidence["source_sha256"],
                proposal_cents=proposed, action=action, accepted_cents=cents,
                reviewer=reviewer, execution_mode=mode)


def record(directory, source, database, action, cents, reviewer, *, mode="operator_assisted"):
    """A decision is immutable. Repeating the same decision returns its first record."""
    key, evidence = verify(directory, source)
    decision = _decision(key, evidence, action, cents, reviewer, mode)
    body = canonical(decision).decode()
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS reviews ("
            "evidence TEXT PRIMARY KEY, body TEXT NOT NULL, recorded_at TEXT NOT NULL)"
        )
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT body, recorded_at FROM reviews WHERE evidence=?", (key,)).fetchone()
        if row:
            if row[0] != body:
                raise ValueError("Evidence already has a different decision")
            return dict(decision, recorded_at=row[1])
        stamp = datetime.now(timezone.utc).isoformat()
        connection.execute("INSERT INTO reviews VALUES (?, ?, ?)", (key, body, stamp))
    return dict(decision, recorded_at=stamp)


def _open_audit_database(database):
    path = Path(database).resolve()
    if not path.is_file():
        raise ValueError("No review database")
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def _read_decision(connection, key, evidence):
    row = connection.execute(
        "SELECT body, recorded_at FROM reviews WHERE evidence=?", (key,)
    ).fetchone()
    if row is None:
        return None
    # The lookup key alone cannot catch a decision copied from another receipt.
    try:
        stored = json.loads(row[0])
        action = stored["action"]
        replacement = stored["accepted_cents"] if action == "correct" else None
        expected = _decision(key, evidence, action, replacement,
                             stored["reviewer"], stored["execution_mode"])
        if row[0] != canonical(expected).decode():
            raise ValueError("Decision fields do not match the receipt")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("Stored decision is invalid for this evidence") from error
    return dict(expected, recorded_at=row[1])


def audit(directory, source, database):
    key, evidence = verify(directory, source)
    with closing(_open_audit_database(database)) as connection:
        decision = _read_decision(connection, key, evidence)
    if decision is None:
        raise ValueError("No decision for this evidence")
    return {"evidence": evidence, "decision": decision}


def audit_batch(manifest_path, database):
    """Export one row per verified source, including receipts awaiting review."""
    manifest_path = Path(manifest_path)
    entries = _load_manifest(manifest_path)
    if not isinstance(entries, list) or not entries:
        raise ValueError("Batch manifest must be a nonempty list of receipts")
    verified = []
    sources = set()
    for entry in entries:
        if (not isinstance(entry, dict) or set(entry) != {"source", "evidence"}
                or any(not isinstance(value, str) or not value.strip()
                       for value in entry.values())):
            raise ValueError("Batch manifest entries require source and evidence paths")
        key, evidence = verify(manifest_path.parent / entry["evidence"],
                               manifest_path.parent / entry["source"])
        source = evidence["source_sha256"]
        if source in sources:
            raise ValueError("Duplicate receipt source in batch manifest")
        sources.add(source)
        verified.append((key, evidence))
    rows = []
    counts = dict(approve=0, correct=0, reject=0, pending=0)
    # Keep the entire export on one SQLite read snapshot.
    with closing(_open_audit_database(database)) as connection, connection:
        connection.execute("BEGIN")
        for key, evidence in verified:
            decision = _read_decision(connection, key, evidence)
            counts["pending" if decision is None else decision["action"]] += 1
            rows.append(dict(evidence_sha256=key, evidence=evidence, decision=decision))
    return {"counts": counts, "rows": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare")
    build.add_argument("source", type=Path)
    build.add_argument("output", type=Path)
    build.add_argument("--include-source", action="store_true",
                       help="Embed the full unmasked receipt in the private review HTML")
    build.add_argument("--model", type=Path, default=Path("/usr/share/tesseract-ocr/5/tessdata/eng.traineddata"))
    for name in ("record", "audit"):
        command = commands.add_parser(name)
        command.add_argument("source", type=Path)
        command.add_argument("evidence", type=Path)
        command.add_argument("database", type=Path)
        if name == "record":
            command.add_argument("action", choices=("approve", "correct", "reject"))
            command.add_argument("--cents", type=int)
            command.add_argument("--reviewer", required=True)
            command.add_argument("--test-assisted", action="store_true")
    batch = commands.add_parser("audit-batch")
    batch.add_argument("manifest", type=Path)
    batch.add_argument("database", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare(args.source, args.model, args.output, include_source=args.include_source)
    elif args.command == "record":
        result = record(args.evidence, args.source, args.database, args.action, args.cents,
                        args.reviewer, mode="test_assisted" if args.test_assisted else "operator_assisted")
    elif args.command == "audit-batch":
        result = audit_batch(args.manifest, args.database)
    else:
        result = audit(args.evidence, args.source, args.database)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
