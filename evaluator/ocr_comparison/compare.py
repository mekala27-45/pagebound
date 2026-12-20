"""Run or replay a fixed, local OCR comparison. No downloads or production inputs."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from evaluator.crop_ocr import sha, score_text, summarize

HERE = Path(__file__).resolve().parent
IDS = ('heading-pressure', 'heading-temperature', 'table-pressure', 'table-temperature')


def load_plan(plan_path, expected_sha):
    plan_path = Path(plan_path)
    if sha(plan_path) != expected_sha:
        raise ValueError('Plan digest mismatch')
    plan = json.loads(plan_path.read_text())
    if (plan['schema_version'] != 1 or plan['psm'] != [6,11] or
            plan['language'] != 'eng' or plan['oem'] != 1 or
            plan['thread_limit'] != 1 or plan['timeout_seconds'] != 30 or
            [c['id'] for c in plan['cases']] != list(IDS)):
        raise ValueError('Unexpected comparison plan')
    for case in plan['cases']:
        score_text(case['reference'], '')  # Reject undefined reference denominators.
        if sha(plan_path.parent / 'inputs' / (case['id'] + '.png')) != case['image_sha256']:
            raise ValueError('Input image digest mismatch')
    return plan


def prediction(raw):
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8')), delimiter='\t', quoting=csv.QUOTE_NONE)
    if not reader.fieldnames or not {'level','text'}.issubset(reader.fieldnames):
        raise ValueError('Invalid OCR TSV columns')
    words = []
    for row in reader:
        if row.get('level') == '5':
            if not isinstance(row.get('text'), str):
                raise ValueError('Malformed OCR TSV word')
            if row['text'].strip(): words.append(row['text'])
    return ' '.join(words)


def write_json(path, data):
    Path(path).write_text(json.dumps(data,indent=2)+'\n')


def run(plan_path, expected_sha, tessdata, output):
    plan_path, tessdata, output = Path(plan_path), Path(tessdata), Path(output)
    plan = load_plan(plan_path,expected_sha)
    executable = shutil.which('tesseract')
    model = tessdata / 'eng.traineddata'
    if not executable or sha(executable) != plan['engine_sha256'] or sha(model) != plan['model_sha256']:
        raise ValueError('Pinned local OCR engine/model unavailable; nothing downloaded')
    version = subprocess.run([executable,'--version'],capture_output=True,text=True,
                             check=True,timeout=10).stdout.splitlines()[0]
    if version != plan['engine_version']: raise ValueError('Unexpected OCR version')
    output.mkdir(parents=True,exist_ok=False)
    receipt = {'schema_version':1,'execution_mode':'fresh_local_synthetic_ocr_comparison',
               'plan_sha256':expected_sha,'runner_sha256':sha(__file__),
               'engine_sha256':sha(executable),'model_sha256':sha(model),
               'engine_version':version,'benchmark_trials':0,'trials':[]}
    write_json(output/'receipt.json',receipt)
    for case in plan['cases']:
        image = plan_path.parent/'inputs'/(case['id']+'.png')
        for mode in plan['psm']:
            stem = f"{case['id']}-psm{mode}"
            command = [executable,str(image),'stdout','--tessdata-dir',str(tessdata.resolve()),
                       '-l','eng','--oem','1','--psm',str(mode),'tsv']
            try:
                result = subprocess.run(command,capture_output=True,timeout=30,
                                        env={**os.environ,'OMP_THREAD_LIMIT':'1'})
                raw, error = result.stdout, result.stderr
                status, code = ('success' if result.returncode == 0 else 'failed'), result.returncode
            except subprocess.TimeoutExpired as exc:
                raw, error, status, code = exc.stdout or b'', exc.stderr or b'', 'timeout', None
            (output/(stem+'.tsv')).write_bytes(raw)
            (output/(stem+'.stderr')).write_bytes(error)
            receipt['trials'].append({'case':case['id'],'psm':mode,'status':status,'returncode':code,
                                     'raw_sha256':sha(output/(stem+'.tsv')),
                                     'stderr_sha256':sha(output/(stem+'.stderr'))})
            write_json(output/'receipt.json',receipt)
    # Refuse scoring if any input changed while the model was running.
    load_plan(plan_path,expected_sha)
    if sha(model) != plan['model_sha256'] or sha(executable) != plan['engine_sha256']:
        raise ValueError('OCR engine/model changed during inference; raw evidence retained')
    return evaluate(plan_path,expected_sha,output)


def evaluate(plan_path, expected_sha, output):
    plan = load_plan(plan_path,expected_sha)
    output = Path(output)
    receipt = json.loads((output/'receipt.json').read_text())
    for key, expected in [('plan_sha256',expected_sha),('engine_sha256',plan['engine_sha256']),
                           ('model_sha256',plan['model_sha256']),('engine_version',plan['engine_version'])]:
        if receipt[key] != expected: raise ValueError('Receipt identity mismatch')
    planned = [(c['id'],m) for c in plan['cases'] for m in plan['psm']]
    if [(r['case'],r['psm']) for r in receipt['trials']] != planned:
        raise ValueError('Missing, duplicated or reordered planned trials')
    references = {c['id']:c['reference'] for c in plan['cases']}
    rows = []
    for trial in receipt['trials']:
        stem = f"{trial['case']}-psm{trial['psm']}"
        for suffix, key in [('.tsv','raw_sha256'),('.stderr','stderr_sha256')]:
            if sha(output/(stem+suffix)) != trial[key]: raise ValueError('Raw evidence digest mismatch')
        status, code = trial['status'], trial['returncode']
        if not ((status == 'success' and type(code) is int and code == 0) or
                (status == 'failed' and type(code) is int and code != 0) or
                (status == 'timeout' and code is None)):
            raise ValueError('Invalid trial status')
        text = prediction((output/(stem+'.tsv')).read_bytes()) if status == 'success' else None
        rows.append({'case':trial['case'],'psm':trial['psm'],'status':status,'prediction':text,
                     'score':score_text(references[trial['case']],text) if text is not None else None})
    summaries = {}
    for mode in plan['psm']:
        subset = [r for r in rows if r['psm'] == mode]
        failed = sum(r['status'] != 'success' for r in subset)
        # No complete-mode WER is reported when failed/missing output makes it undefined.
        summaries[str(mode)] = {'planned_cases':len(subset),'failed_cases':failed,
                                'score':None if failed else summarize([r['score'] for r in subset])}
    return {'schema_version':1,'execution_mode':'frozen_synthetic_comparison_scoring',
            'plan_sha256':expected_sha,'receipt_sha256':sha(output/'receipt.json'),
            'scorer_sha256':sha(__file__),'benchmark_trials':0,'cases':rows,'summary':summaries}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['run','score'])
    parser.add_argument('--plan',type=Path,default=HERE/'plan.json')
    parser.add_argument('--plan-sha256',required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--tessdata',type=Path)
    args = parser.parse_args()
    if args.action == 'run':
        if args.tessdata is None: parser.error('run requires --tessdata')
        report = run(args.plan,args.plan_sha256,args.tessdata,args.output)
        write_json(args.output/'score.json',report)
    else:
        report = evaluate(args.plan,args.plan_sha256,args.output)
    print(json.dumps(report,indent=2))
