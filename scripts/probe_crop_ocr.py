"""Run one local Tesseract crop probe, separate from the frozen model study."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))
from pagebound.geometry import validate_polygon
from pagebound.identity import ContractError, file_digest, write_json
from scripts.demo_layout_review import run as review


def map_words(tsv, frame):
    """Tesseract TSV uses top-left crop pixels; preserve the raw TSV separately."""
    words = []
    reader = csv.DictReader(io.StringIO(tsv), delimiter='\t', quoting=csv.QUOTE_NONE)
    required = {'level', 'left', 'top', 'width', 'height', 'conf', 'text'}
    if not reader.fieldnames or not required.issubset(reader.fieldnames):
        raise ContractError('Missing OCR TSV columns')
    x0, y0, x1, y1 = frame['raster_bounds']
    width, height = frame['width'], frame['height']
    if width != x1-x0 or height != y1-y0:
        raise ContractError('OCR pixel frame does not match crop bounds')
    for row in reader:
        if row['level'] != '5' or not row['text'].strip():
            continue
        try:
            left, top, w, h = [int(row[k]) for k in ('left', 'top', 'width', 'height')]
            confidence = float(row['conf'])
        except (TypeError, ValueError) as exc:
            raise ContractError('Malformed OCR word') from exc
        if not 0 <= confidence <= 100 or w <= 0 or h <= 0:
            raise ContractError('Invalid OCR confidence or extent')
        local = [[left,top],[left+w,top],[left+w,top+h],[left,top+h]]
        validate_polygon(local, width, height)
        words.append({'text': row['text'], 'engine_confidence': confidence,
                      'crop_polygon': local,
                      'polygon': [[x+x0,y+y0] for x,y in local]})
    return words


def run(output, tessdata, crop_index=0, psm=6):
    if type(psm) is not int or psm not in (6, 11):
        raise ContractError("PSM must be integer 6 (uniform block) or 11 (sparse text)")
    if type(crop_index) is not int or not 0 <= crop_index < 4:
        raise ContractError("Crop index must be an integer from 0 to 3")
    executable = shutil.which('tesseract')
    if not executable:
        raise ContractError('Install Tesseract locally before running this optional probe')
    model = Path(tessdata) / 'eng.traineddata'
    if not model.is_file():
        raise ContractError('Explicit tessdata directory must contain eng.traineddata')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    version = subprocess.run([executable, '--version'], capture_output=True, text=True,
                             check=True, timeout=10).stdout
    report = review(output / 'review', 'SYN-PROBE pressure', export_crops=True)
    manifest = json.loads((output / 'review/crops/manifest.json').read_text())
    if crop_index >= len(manifest['crops']):
        raise ContractError('Requested crop was not retrieved')
    crop = manifest['crops'][crop_index]
    image = output / 'review/crops' / crop['file']
    if file_digest(image) != crop['sha256']:
        raise ContractError('Exported crop changed before OCR')
    model_hash = file_digest(model)
    command = [executable, str(image), 'stdout', '--tessdata-dir', str(Path(tessdata).resolve()),
               '-l', 'eng', '--oem', '1', '--psm', str(psm), 'tsv']
    completed = subprocess.run(command, capture_output=True, timeout=30,
                               env={**os.environ, 'OMP_THREAD_LIMIT': '1'})
    (output / 'ocr.tsv').write_bytes(completed.stdout)
    (output / 'stderr.txt').write_bytes(completed.stderr)
    if completed.returncode:
        raise ContractError(f'OCR failed with code {completed.returncode}; raw output retained')
    if file_digest(model) != model_hash or file_digest(image) != crop['sha256']:
        raise ContractError('Model or crop changed during OCR')
    words = map_words(completed.stdout.decode('utf-8'), crop['crop_frame'])
    receipt = {
        'schema_version': 1, 'execution_mode': 'local_tesseract_crop_probe',
        'fresh_model_inference': True, 'input_kind': 'authored_synthetic_probe',
        'benchmark_trials': 0, 'semantic_support': 'not_evaluated',
        'engine_version': version.splitlines()[0], 'engine_sha256': file_digest(executable),
        'model_sha256': model_hash, 'language': 'eng', 'oem': 1, 'psm': psm,
        'thread_limit': 1, 'timeout_seconds': 30,
        'raw_tsv_sha256': file_digest(output / 'ocr.tsv'),
        'stderr_sha256': file_digest(output / 'stderr.txt'),
        'crop_manifest_sha256': file_digest(output / 'review/crops/manifest.json'),
        'crop': crop, 'words': words, 'word_count': len(words),
        'retained_region_text': report['matches'][crop_index]['text'],
        'comparison_note': 'Retained Docling text is context, not independent ground truth.',
    }
    write_json(output / 'receipt.json', receipt)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tessdata', type=Path, required=True)
    parser.add_argument('--crop-index', type=int, default=0)
    parser.add_argument('--psm', type=int, choices=(6, 11), default=6,
                        help='6: uniform block (default); 11: sparse text')
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.tessdata, args.crop_index, args.psm), indent=2))
