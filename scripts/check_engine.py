#!/usr/bin/env python3
"""Report missing separately authorized C engine components without substitution."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'c-rpr3'
spec=json.loads((root/'ENGINE_REQUIRED.json').read_text())
missing=[];changed=[]
for name,want in spec['files'].items():
 p=root/name
 if not p.is_file():missing.append(name)
 elif hashlib.sha256(p.read_bytes()).hexdigest()!=want:changed.append(name)
f=root/'freeze.json'
if not f.is_file():missing.append('freeze.json')
elif hashlib.sha256(f.read_bytes()).hexdigest()!=spec['freeze_sha256']:changed.append('freeze.json')
ok=not missing and not changed
print(json.dumps({'status':'PRIVATE_COMPONENTS_PRESENT' if ok else 'ENGINE_NOT_AVAILABLE','missing':missing,'changed':changed,'public_package_independently_rerunnable':False,'requirement':spec['requirement'],'fallback_engine':None},indent=2))
raise SystemExit(0 if ok else 2)
