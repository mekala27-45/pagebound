"""Paired public-document pilot. Replay is offline and standard-library only."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess

from evaluator.crop_ocr import score_text, sha, summarize
from evaluator.ocr_comparison.compare import prediction

HERE = Path(__file__).resolve().parent
PLAN = '83cc198093052635abf715ce786c04e6e2bfffc8eeb1622cbab0b45053c22c16'
EVIDENCE = HERE.parents[1] / 'artifacts/public-ocr/2026-12-13.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_plan(path=HERE / 'plan.json'):
    data = path.read_bytes()
    if digest(data) != PLAN:
        raise ValueError('Changed public pilot plan')
    plan = json.loads(data)
    if (sha(HERE.parent / 'crop_ocr.py') != plan['scorer_sha256'] or
            sha(HERE.parent / 'ocr_comparison/compare.py') != plan['parser_sha256']):
        raise ValueError('Scoring code changed')
    return plan


def crops(source, plan):
    data = source.read_bytes()
    if digest(data) != plan['source_sha256']:
        raise ValueError('Unexpected source PDF')
    import pypdfium2 as pdfium

    if str(pdfium.PDFIUM_INFO) != plan['pdfium']:
        raise ValueError('Unexpected PDFium build')
    with pdfium.PdfDocument(data) as doc:
        page = doc[plan['page'] - 1]
        image = page.render(scale=plan['dpi'] / 72).to_pil().convert('RGB')
        native = page.get_textpage()
        if list(image.size) != plan['size'] or digest(image.tobytes()) != plan['rgb_sha256']:
            raise ValueError('Page raster mismatch')
        images = {}
        for case in plan['cases']:
            left, top, right, bottom = case['box']
            # Frozen page is unrotated, two pixels per PDF point, origin bottom left.
            text = native.get_text_bounded(left / 2, (image.height - bottom) / 2,
                                           right / 2, (image.height - top) / 2)
            if ' '.join(text.split()) != case['reference']:
                raise ValueError('Native reference mismatch')
            buf = io.BytesIO()
            image.crop(case['box']).save(buf, format='PNG', compress_level=0)
            if digest(buf.getvalue()) != case['png_sha256']:
                raise ValueError('Crop PNG mismatch')
            images[case['id']] = buf.getvalue()
    return images


def identity(plan):
    return dict(plan_sha256=PLAN, runner_sha256=sha(__file__),
                engine_sha256=plan['engine_sha256'], model_sha256=plan['model_sha256'],
                execution='local_public_development_ocr', benchmark_trials=0)


def trials(plan):
    for case in plan['cases']:
        for mode in plan['psm']:
            yield case, mode


def run(source, tessdata, output):
    plan = load_plan()
    images = crops(source, plan)
    exe = shutil.which('tesseract')
    model = tessdata / 'eng.traineddata'
    if not exe or sha(exe) != plan['engine_sha256'] or sha(model) != plan['model_sha256']:
        raise ValueError('Pinned Tesseract and English model required')
    version = subprocess.check_output([exe, '--version'], timeout=10, text=True).splitlines()[0]
    if version != plan['engine_version']:
        raise ValueError('Engine version mismatch')
    output.parent.mkdir(exist_ok=True, parents=True)
    receipt = dict(identity(plan), trials=[])
    # Exclusive creation protects prior runs. Checkpoint even failed calls.
    with output.open('x', encoding='utf-8') as handle:
        for case, mode in trials(plan):
            cmd = [exe, 'stdin', 'stdout', '--tessdata-dir', str(tessdata.resolve()),
                   '-l', plan['language'], '--oem', str(plan['oem']), '--psm', str(mode), 'tsv']
            try:
                result = subprocess.run(cmd, input=images[case['id']], capture_output=True,
                                        timeout=plan['timeout_seconds'],
                                        env={**os.environ, 'OMP_THREAD_LIMIT': str(plan['thread_limit'])})
                code, raw, err = result.returncode, result.stdout, result.stderr
            except subprocess.TimeoutExpired as exc:
                code, raw, err = None, exc.stdout or b'', exc.stderr or b''
            row = dict(case=case['id'], psm=mode, returncode=code, png_sha256=case['png_sha256'])
            for key, value in [('tsv', raw), ('stderr', err)]:
                row[key] = base64.b64encode(value).decode('ascii')
                row[key + '_sha256'] = digest(value)
            receipt['trials'].append(row)
            handle.seek(0)
            json.dump(receipt, handle, indent=2)
            handle.write('\n')
            handle.truncate()
            handle.flush()
    if sha(exe) != plan['engine_sha256'] or sha(model) != plan['model_sha256']:
        raise ValueError('Engine or model changed during inference')
    return replay(output)


def replay(path=EVIDENCE):
    plan = load_plan()
    record = json.loads(path.read_bytes())
    rows = record.pop('trials')
    if record != identity(plan):
        raise ValueError('Receipt identity mismatch')
    details = []
    for (case, mode), row in zip(trials(plan), rows, strict=True):
        if (row['case'], row['psm'], row['png_sha256']) != (case['id'], mode, case['png_sha256']):
            raise ValueError('Trial identity or order mismatch')
        payload = {}
        for key in ('tsv', 'stderr'):
            payload[key] = base64.b64decode(row[key], validate=True)
            if digest(payload[key]) != row[key + '_sha256']:
                raise ValueError('Raw evidence mismatch')
        code = row['returncode']
        if code is not None and type(code) is not int:
            raise ValueError('Invalid exit code')
        status = 'timeout' if code is None else 'success' if code == 0 else 'failed'
        text = prediction(payload['tsv']) if code == 0 else None
        score = score_text(case['reference'], text) if text is not None else None
        details.append(dict(case=case['id'], psm=mode, reference=case['reference'],
                            prediction=text, status=status, score=score))
    totals = {}
    for mode in plan['psm']:
        scores = [r['score'] for r in details if r['psm'] == mode]
        totals[str(mode)] = summarize(scores) if None not in scores else None
    return dict(trials=details, totals=totals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, nargs=3, metavar=('PDF', 'TESSDATA', 'NEW_RECEIPT'))
    args = parser.parse_args()
    print(json.dumps(run(*args.run) if args.run else replay(), indent=2))
