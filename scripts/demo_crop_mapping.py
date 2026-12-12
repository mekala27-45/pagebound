"""Authored crop-coordinate example, with no model execution or accuracy claim."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pagebound.extraction.layout import normalize_document
from pagebound.identity import digest


def run():
    # This is an adapter simulation. These digests bind synthetic metadata,
    # not an actual PDF/raster; none of the rows is admission-ready evidence.
    crop = {"width": 50, "height": 50, "raster_bounds": [60, 80, 160, 180]}
    document = {"texts": [{"text": "SYNTHETIC pressure 12 kPa", "prov": [{
        "page_no": 1,
        "bbox": {"l": 10, "t": 20, "r": 30, "b": 40, "coord_origin": "TOPLEFT"},
    }]}]}
    mappings = []
    for index in (0, 1):
        render = {
            "packet_id": "SYN-CROP", "page_id": f"SYN-CROP-p{index}",
            "physical_page_index": index, "rendering": "digital",
            "width": 200, "height": 220,
            "source_sha256": digest({"simulation_source": "two pages"}),
            "sha256": digest({"simulation_raster": index}),
        }
        row = normalize_document(document, render, converted_page_number=1, crop_frame=crop)[0]
        mappings.append({key: row[key] for key in (
            "page_id", "converted_page_number", "crop_frame", "polygon",
        )})
    return {
        "execution_mode": "authored_coordinate_simulation",
        "fresh_model_inference": False, "benchmark_trials": 0,
        "admission_ready_evidence": False, "mappings": mappings,
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
