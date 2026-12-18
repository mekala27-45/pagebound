"""Retrospective scoring of synthetic OCR probes, isolated from runtime."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import unicodedata

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tokens(text):
    if not isinstance(text, str):
        raise ValueError('Reference and prediction must be strings')
    return unicodedata.normalize('NFC', text).split()


def score_text(reference, prediction):
    expected, actual = tokens(reference), tokens(prediction)
    if not expected:
        raise ValueError('Empty reference has undefined word error rate')
    previous = list(range(len(actual) + 1))
    for i, left in enumerate(expected, 1):
        current = [i]
        for j, right in enumerate(actual, 1):
            current.append(min(previous[j] + 1, current[j-1] + 1,
                               previous[j-1] + (left != right)))
        previous = current
    edits = previous[-1]
    return {'reference_words': len(expected), 'predicted_words': len(actual),
            'word_edits': edits, 'word_error_rate': edits / len(expected),
            'exact_match': expected == actual}


def summarize(rows):
    if not rows:
        raise ValueError('No planned cases')
    total = sum(row['reference_words'] for row in rows)
    edits = sum(row['word_edits'] for row in rows)
    return {'cases': len(rows), 'reference_words': total, 'word_edits': edits,
            'micro_word_error_rate': edits / total,
            'exact_match_cases': sum(row['exact_match'] for row in rows)}


def evaluate(root=ROOT):
    root = Path(root)
    reference_path = root / 'evaluator/crop_ocr_reference.json'
    reference = json.loads(reference_path.read_text())
    if sha(root / 'scripts/probe_environment.py') != reference['authoring_script_sha256']:
        raise ValueError('Reference authoring source changed')
    rows = []
    for case in reference['cases']:
        # Case names are a closed set; no annotation-controlled arbitrary paths.
        if case['id'] not in ('table', 'heading'):
            raise ValueError('Unknown probe case')
        folder = root / 'artifacts/crop-ocr/2026-12-09' / case['id']
        receipt_path = folder / 'receipt.json'
        if sha(receipt_path) != case['receipt_sha256']:
            raise ValueError('Pinned receipt changed')
        receipt = json.loads(receipt_path.read_text())
        for filename, key in [('ocr.tsv', 'raw_tsv_sha256'), ('stderr.txt', 'stderr_sha256'),
                              ('crop-manifest.json', 'crop_manifest_sha256')]:
            if sha(folder / filename) != receipt[key]:
                raise ValueError('Raw evidence digest mismatch')
        reader = csv.DictReader(io.StringIO((folder / 'ocr.tsv').read_text()),
                                delimiter='\t', quoting=csv.QUOTE_NONE)
        if not reader.fieldnames or not {'level', 'text'}.issubset(reader.fieldnames):
            raise ValueError('Invalid TSV schema')
        words = [row['text'] for row in reader if row['level'] == '5' and row['text'].strip()]
        if words != [word['text'] for word in receipt['words']] or len(words) != receipt['word_count']:
            raise ValueError('TSV and receipt words disagree')
        prediction = ' '.join(words)
        rows.append({'case': case['id'], 'receipt_sha256': case['receipt_sha256'],
                     'reference': case['text'], 'prediction': prediction,
                     **score_text(case['text'], prediction)})
    if len(rows) != 2 or {row['case'] for row in rows} != {'table', 'heading'}:
        raise ValueError('Require exactly one table and one heading case')
    return {'schema_version': 1, 'execution_mode': 'retrospective_synthetic_probe_scoring',
            'fresh_model_inference': False, 'benchmark_trials': 0,
            'reference_sha256': sha(reference_path), 'scorer_sha256': sha(Path(__file__)),
            'normalization': 'NFC and whitespace splitting; case, signs and punctuation preserved',
            'cases': rows, 'summary': summarize(rows),
            'limitation': 'Two previously observed synthetic crops; not held-out or preregistered evaluation.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    payload = json.dumps(evaluate(), indent=2) + '\n'
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x') as stream:
            stream.write(payload)
    print(payload, end='')
