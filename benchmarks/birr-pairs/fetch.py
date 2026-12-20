"""Verify source bytes against advance pins. No image decoding."""
import subprocess,hashlib,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent
COMMIT='e7d866a9be8002a814dfe1586601a2a3d2873634'
PINS={
 '1873-002':('3019beea2618abec30df41d3769e279da4efc065',8542543),
 '1873-003':('bb258c7c8e472bdf05f6b023f090f08455de28f5',8371151)}
def verify(key):
 path=ROOT/'sources'/(key+'.png')
 url=f'https://raw.githubusercontent.com/floriancochard/extract-data-from-paper/{COMMIT}/src/data/input/1873/{key}.png'
 blob,n=PINS[key]
 raw=path.read_bytes() if path.exists() else subprocess.check_output(['curl','--fail','--silent','--show-error','--location','--max-time','120','--max-filesize',str(n),url])
 assert len(raw)==n and hashlib.sha1(f'blob {n}\0'.encode()+raw).hexdigest()==blob
 if not path.exists():path.write_bytes(raw)
 return dict(name=path.name,source=url,git_blob=blob,bytes=n,sha256=hashlib.sha256(raw).hexdigest())
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=2) as pool:pins=list(pool.map(verify,PINS))
 body=json.dumps(pins,ensure_ascii=False,indent=2)+'\n'
 out=ROOT/'SOURCES.json'
 if out.exists():assert out.read_text()==body
 else:out.write_text(body)
 print(body)
