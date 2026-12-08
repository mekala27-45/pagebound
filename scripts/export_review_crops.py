"""Export review images from a verified raster. No model execution."""
import hashlib
import io
from math import ceil, floor
from pathlib import Path

from pagebound.geometry import bind_overlay
from pagebound.identity import ContractError, digest, file_digest, require_digest, write_json


def export_crops(report, raster, output):
    """Create a new directory; publish the manifest only after all crops exist.

    Hashes establish content consistency, not authenticity or semantic support.
    The report must come from the receipt-verified local review pipeline.
    """
    from PIL import Image

    raw = Path(raster).read_bytes()
    raster_digest = hashlib.sha256(raw).hexdigest()
    if raster_digest != require_digest(report["render_digest"]):
        raise ContractError("Review raster digest mismatch")
    source_digest = require_digest(report["source_digest"])
    matches = report["matches"]
    if not isinstance(matches, list) or len(matches) > 4:
        raise ContractError("Expected at most four review matches")
    planned = []
    with Image.open(io.BytesIO(raw)) as image:
        width, height = image.size
        for row in matches:
            if row["source_digest"] != source_digest:
                raise ContractError("Cross-source review evidence")
            if (row["image_width"], row["image_height"]) != (width, height):
                raise ContractError("Review raster dimensions mismatch")
            poly = bind_overlay(row, {"sha256": raster_digest, "width": width, "height": height})
            bounds = [floor(min(p[0] for p in poly)), floor(min(p[1] for p in poly)),
                      ceil(max(p[0] for p in poly)), ceil(max(p[1] for p in poly))]
            planned.append((row, bounds))
        output = Path(output)
        output.mkdir(parents=True, exist_ok=False)
        receipts = []
        for index, (row, bounds) in enumerate(planned):
            filename = f"crop-{index + 1}.png"
            with image.crop(bounds) as crop:
                crop.save(output / filename)
            receipts.append({
                "file": filename, "sha256": file_digest(output / filename),
                "region_id": row["id"], "page_id": row["page_id"],
                "source_digest": source_digest, "render_digest": raster_digest,
                "polygon": row["polygon"],
                "crop_frame": {"width": bounds[2] - bounds[0], "height": bounds[3] - bounds[1],
                               "raster_bounds": bounds},
            })
    manifest = {
        "schema_version": 1, "execution_mode": "retained_probe_crop_export",
        "fresh_model_inference": False, "benchmark_trials": 0,
        "semantic_support": "not_evaluated", "report_digest": digest(report),
        "crops": receipts,
    }
    write_json(output / "manifest.json", manifest)
    return manifest
