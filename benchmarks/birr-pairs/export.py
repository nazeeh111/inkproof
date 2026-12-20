"""Freeze independent anonymous test fields and sealed lookup tables."""
from pathlib import Path
from PIL import Image
from hashlib import sha256
import json
from sheets import confirm,commit,jrows,read_seeds,rng,encode,writecheck
from geometry import field
from seal import lines
def output():
    for fn in ('SELECTION.sha256','READING.sha256','REFERENCE.sha256','FIRST.sha256','SECOND.sha256'):confirm(fn)
    rows=lines('sealed/all-readings.jsonl')
    pairs=lines('sealed/matched.jsonl')
    selected={p[k] for p in pairs for k in ('leading','internal')}
    assert len(selected)==2*len(pairs)
    seeds=read_seeds()
    order=sorted((d for d in rows if d['id'] in selected),key=lambda d:rng(seeds,'predictions',d))
    names={d['id']:rng(seeds,'opaque',d)[:32] for d in order}
    assert len(set(names.values()))==len(selected)
    src={n:Image.open(f'sources/1873-{n:03}.png') for n in (2,3)}
    paths=['export.py','REFERENCE.sha256','sealed/key.jsonl','sealed/pairs.jsonl','order.txt']
    key=[]
    for d in order:
        uid=names[d['id']]
        assert d['decision']=='agree' and d['first']==d['second']
        item={k:d[k] for k in ('page','spread','month','day','column','box','width','height')}
        key.append(dict(id=uid,text=d['first'],source_id=d['id'],**item))
        view=field(src[d['spread']],d['box'])
        image_path=Path('views',uid+'.png')
        writecheck(image_path,encode(view))
        with Image.open(image_path) as v:
            assert v.mode=='RGBA' and v.size==(80,44) and not v.info
            assert v.tobytes()==view.tobytes() and v.crop((12,6,68,38)).tobytes()==src[d['spread']].crop(d['box']).tobytes()
        paths.append(str(image_path))
    jrows(paths[2],key)
    jrows(paths[3],[dict(p,leading=names[p['leading']],internal=names[p['internal']]) for p in pairs])
    assert set(Path('views').iterdir())==set(map(Path,paths[5:]))
    digit_key={names[p[k]]:p['digits'] for p in pairs for k in ('leading','internal')}
    assert len(digit_key)==len(key)
    digit_rows=[]
    for k in key:
        digits=digit_key[k['id']]
        assert len(digits)==3 and digits.isascii() and digits.isdecimal()
        assert digits==k['text'].replace('·','')
        digit_rows.append(dict(id=k['id'],digits=digits))
    jrows('digits.jsonl',digit_rows)
    paths.append('digits.jsonl')
    writecheck('order.txt',''.join(k['id']+'\n' for k in key).encode())
    commit('VIEWS.sha256',paths)
    confirm('VIEWS.sha256')
if __name__=='__main__':output()
