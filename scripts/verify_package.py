#!/usr/bin/env python3
"""Verify the public allowlist and recompute saved C evidence; never run an engine."""
import argparse,hashlib,json,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--replay',action='store_true')
 ap.add_argument('--out',type=Path,default=ROOT/'verification/public-c-replay')
 a=ap.parse_args()
 manifest=json.loads((ROOT/'PUBLIC_FILES.json').read_text())
 bad=[]
 for name,want in manifest['files'].items():
  path=ROOT/name
  if Path(name).is_absolute() or '..' in Path(name).parts or path.is_symlink():bad.append(name);continue
  if not path.is_file() or path.stat().st_size!=want['bytes'] or sha(path)!=want['sha256']:bad.append(name)
 result={'status':'FAIL' if bad else 'PASS','files_verified':len(manifest['files']),'changed_or_missing':bad,'fresh_engine_execution_reproduced':False,'cross_architecture_complete':False,'scope':'Public saved-evidence verification only; original engine and prepared execution fixture are withheld.'}
 if bad:print(json.dumps(result,indent=2));return 1
 if a.replay:
  if a.out.exists():raise SystemExit('Choose a fresh --out directory; previous evidence is never overwritten')
  d=ROOT/'c-rpr3/saved-analysis'
  command=[sys.executable,'-S',str(d/'verify_saved_c.py'),'--facts',str(d/'inputs'),'--run',str(d/'results/x86-native/engine'),'--compare-to',str(d/'results/x86-portablecrypto/engine'),'--out',str(a.out)]
  run=subprocess.run(command)
  if run.returncode:result['status']='FAIL';result['saved_result_replay']='FAIL'
  else:
   v=json.loads((a.out/'verification.json').read_text())
   golden=d/'verification/replay-attempt001'
   diffs=[]
   for name in ('summary.json','case-scores.jsonl','differences.jsonl'):
    if not (golden/name).is_file() or (golden/name).read_bytes()!=(a.out/name).read_bytes():diffs.append(name)
   passed=v.get('status')=='PASS' and v.get('comparison_status')=='PASS' and not diffs
   result.update(status='PASS' if passed else 'FAIL',saved_result_replay='PASS' if passed else 'FAIL',recalculated_output_differences=diffs,factual_wrong_answer_unique_cases=v.get('factual_wrong_answer_unique_cases'),clarification_cases=v.get('clarification_cases'))
 print(json.dumps(result,indent=2));return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
