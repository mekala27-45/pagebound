"""Search retained learned layout output. No model download or fresh inference."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from pagebound.extraction.layout import normalize_document
from pagebound.geometry import Affine, validate_polygon
from pagebound.identity import digest, file_digest, read_json, write_json
from pagebound.retrieval import RegionIndex
from scripts.check_probes import verify


def review(document, render, query):
    rows = normalize_document(document, render)
    for row in rows:
        validate_polygon(row["polygon"], render["width"], render["height"])
    extraction = digest(document)
    index = RegionIndex(rows, render["packet_id"], render["rendering"], extraction)
    matches = index.search(query)
    return {
        "execution_mode": "retained_probe_replay",
        "input_kind": "authored_synthetic_probe",
        "fresh_model_inference": False,
        "benchmark_trials": 0,
        "semantic_support": "not_evaluated",
        "status": "evidence_found" if matches else "insufficient_evidence",
        "query": query,
        "source_digest": render["source_sha256"],
        "render_digest": render["sha256"],
        "extraction_digest": extraction,
        "index_digest": index.identity,
        "regions_indexed": len(rows),
        "matches": matches,
    }


def run(output, query, *, export_crops=False):
    # Verify all retained receipts before consuming any learned extraction.
    manifest, _ = verify(ROOT)
    import pypdfium2 as pdfium

    output = Path(output)
    if export_crops and (output / "crops").exists():
        raise FileExistsError("Crop export already exists; use a fresh --output directory")
    output.mkdir(parents=True, exist_ok=True)
    source = ROOT / "artifacts/probes/probe.pdf"
    raster = output / "probe-digital.png"
    with pdfium.PdfDocument(source) as pdf:
        page = pdf[0]
        try:
            width, height = page.get_size()
            bitmap = page.render(scale=2)
            try:
                image = bitmap.to_pil().convert("RGB")
                image.save(raster)
                pixel_width, pixel_height = image.size
                image.close()
            finally:
                bitmap.close()
        finally:
            page.close()
    render = {
        "packet_id": "PROBE", "page_id": "PROBE-p0",
        "physical_page_index": 0, "rendering": "digital",
        "source_sha256": file_digest(source), "sha256": file_digest(raster),
        "canonical_width": width, "canonical_height": height,
        "width": pixel_width, "height": pixel_height,
        "transform": asdict(Affine("canonical", "digital", pixel_width / width,
                                   0, 0, pixel_height / height)),
    }
    report = review(read_json(ROOT / "artifacts/probes/docling-document.json"), render, query)
    report["probe_source_commit"] = manifest["source_commit"]
    report["source_pdf"] = "artifacts/probes/probe.pdf"
    report["raster_file"] = raster.name
    write_json(output / "review.json", report)
    if export_crops:
        from scripts.export_review_crops import export_crops as export
        export(report, raster, output / "crops")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", default="SYN-PROBE pressure")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/layout-review")
    parser.add_argument("--export-crops", action="store_true", help="Export verified crop images into a new crops directory")
    args = parser.parse_args()
    report = run(args.output, args.query, export_crops=args.export_crops)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
