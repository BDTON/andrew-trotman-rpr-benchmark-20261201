#!/usr/bin/env python3
"""Download the four pinned public EIA source PDFs and verify exact bytes.

This utility contains no search implementation, model call, private fixture key,
or host access. It does not install anything. Python standard library only.
"""
import argparse, concurrent.futures, datetime, hashlib, json
from pathlib import Path
from urllib.request import urlopen

SOURCES = {
 'december2012.pdf':('https://www.eia.gov/electricity/monthly/archive/december2012.pdf',4649313,'9b66ca04d3f860e963144b9e1e738d72aac4e6355b3004590a7d59eaa55af70b'),
 'january2013.pdf':('https://www.eia.gov/electricity/monthly/archive/january2013.pdf',4731304,'49ed8300a3285e8f76f61bb142b4acfc36ca9422c46d944ffb32f634466a4bed'),
 'January2012.pdf':('https://www.eia.gov/electricity/monthly/archive/January2012.pdf',3068364,'06c7dd76bebc2daa3f35ec987c85158a82a50665ddb6511ff09bc81e691f5b6a'),
 'January2012(Nov).pdf':('https://www.eia.gov/electricity/monthly/archive/January2012%28Nov%29.pdf',3089426,'9f54f517df51b704a38a720d7c8e00d0e4ee32a2e0e798f98cc691a94e6c3864')}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('directory',type=Path);ap.add_argument('--receipt',type=Path)
 a=ap.parse_args();a.directory.mkdir(parents=True,exist_ok=True)
 def get(item):
  name,(url,size,digest)=item;path=a.directory/name;mode='verified_existing' if path.exists() else 'downloaded'
  if path.exists(): data=path.read_bytes()
  else:
   with urlopen(url,timeout=60) as r:
    if r.status!=200: raise RuntimeError(f'HTTP {r.status}: {url}')
    data=r.read()
  got=hashlib.sha256(data).hexdigest()
  if len(data)!=size or got!=digest: raise RuntimeError(f'Source-byte mismatch: {name}; expected {size}/{digest}, got {len(data)}/{got}')
  if not path.exists():
   with path.open('xb') as f:f.write(data)
  return {'filename':name,'url':url,'bytes':size,'sha256':digest,'result':mode}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rows=list(pool.map(get,SOURCES.items()))
 receipt={'status':'PASS','checked_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_count':len(rows),'total_bytes':sum(x['bytes'] for x in rows),'files':rows}
 if a.receipt:
  a.receipt.parent.mkdir(parents=True,exist_ok=True);a.receipt.write_text(json.dumps(receipt,indent=2)+'\n')
 print(json.dumps(receipt,indent=2))
if __name__=='__main__':main()
