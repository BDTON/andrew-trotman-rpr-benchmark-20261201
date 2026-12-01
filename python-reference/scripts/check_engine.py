#!/usr/bin/env python3
"""Explicitly report the absent, separately authorized engine; never substitute one."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = json.loads((ROOT / 'ENGINE_REQUIRED.json').read_text())
missing, changed = [], []
required = dict(spec['files'])
required.update({'index/' + name: value for name, value in spec['portable_index_files'].items()})
required['freeze.json'] = spec['source_freeze_sha256']
for name, expected in required.items():
    path = ROOT / name
    if not path.is_file():
        missing.append(name)
    elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        changed.append(name)
ok = not missing and not changed
print(json.dumps({'status': 'PRIVATE_COMPONENTS_PRESENT' if ok else 'ENGINE_NOT_AVAILABLE',
                  'missing': missing, 'changed': changed,
                  'public_package_independently_rerunnable': False,
                  'requirement': spec['requirement'],
                  'readiness_scope': 'Engine files, portable index and execution freeze only; the native runner must still validate all inputs, source hashes and host conditions.',
                  'fallback_engine': None}, indent=2))
raise SystemExit(0 if ok else 2)
