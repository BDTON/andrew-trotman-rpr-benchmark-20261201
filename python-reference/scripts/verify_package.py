#!/usr/bin/env python3
"""Verify the explicit public payload and optionally replay its saved evidence.

This script does not load or substitute a search engine. A fresh engine run
requires the separately authorized, hash-pinned engine package.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--replay', action='store_true', help='Recalculate saved results after the public input recipe has created data/')
    parser.add_argument('--out', type=Path, default=ROOT / 'verification' / 'public-replay')
    args = parser.parse_args()
    manifest = json.loads((ROOT / 'PUBLIC_FILES.json').read_text())
    bad = []
    for name, wanted in manifest['files'].items():
        path = ROOT / name
        if not path.is_file() or sha(path) != wanted['sha256'] or path.stat().st_size != wanted['bytes']:
            bad.append(name)
    if bad:
        print(json.dumps({'status': 'FAIL', 'changed_or_missing_public_files': bad}, indent=2))
        return 1
    result = {'public_payload': 'PASS', 'files_verified': len(manifest['files']),
              'fresh_search_independently_reproducible': False,
              'reason': 'The original engine and derived integration require separate redistribution clearance and are absent from this public package.'}
    if args.replay:
        if not (ROOT / 'data' / 'input-manifest.json').is_file():
            raise SystemExit('Prepare the pinned public inputs first: python3 -S harness/prepare_inputs.py --out data')
        wanted = json.loads((ROOT / 'inputs' / 'input-manifest.json').read_text())
        actual = json.loads((ROOT / 'data' / 'input-manifest.json').read_text())
        if actual != wanted:
            raise SystemExit('Regenerated input manifest differs from the published freeze')
        args.out.mkdir(parents=True, exist_ok=False)
        command = [sys.executable, '-S', str(ROOT / 'harness/evaluate.py'),
                   '--run', str(ROOT / 'results/x86-attempt-001/engine'),
                   '--data-dir', str(ROOT / 'data'), '--out', str(args.out)]
        subprocess.run(command, check=True)
        mismatches = []
        golden = ROOT / 'results/x86-attempt-001/analysis'
        for path in sorted(golden.iterdir()):
            if path.suffix in ('.json', '.csv', '.jsonl'):
                produced = args.out / path.name
                if not produced.is_file() or produced.read_bytes() != path.read_bytes():
                    mismatches.append(path.name)
        result['saved_evidence_replay'] = 'FAIL' if mismatches else 'PASS'
        result['replay_differences'] = mismatches
        if mismatches:
            print(json.dumps(result, indent=2))
            return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
