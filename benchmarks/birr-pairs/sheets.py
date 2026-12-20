"""Serialize source registration, anonymous independent reading permutations and sheets."""
from hashlib import sha256
from pathlib import Path
from PIL import Image, ImageDraw
import json, io
from geometry import field
import registration
from fetch import verify,PINS
import geometry
N=80
def writecheck(path,raw):
    path=Path(path)
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('existing file differs '+str(path))
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(raw)
def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()
def commit(fn,paths):
    writecheck(fn,''.join(digest(p)+'  '+str(p)+'\n' for p in paths).encode())
    print('lock',fn,digest(fn),flush=True)
def confirm(fn):
    for line in Path(fn).read_text().splitlines():
        h,path=line.split('  ',1)
        if digest(path)!=h:raise ValueError('digest mismatch '+path)
def jrows(path,rows):
    writecheck(path,''.join(json.dumps(d,ensure_ascii=False,sort_keys=True)+'\n' for d in rows).encode())
def rng(seeds,mode,d):
    return sha256((seeds[mode]+'|'+d['id']).encode()).hexdigest()
def encode(im):
    buffer=io.BytesIO()
    im.save(buffer,format='PNG',compress_level=1)
    return buffer.getvalue()
def read_seeds():
    return json.loads(Path('sealed/seeds.json').read_text())
def reading_order(rows,who):
    seeds=read_seeds()
    return sorted((d for d in rows if d['reason']=='eligible'),key=lambda d:rng(seeds,who,d))
def make(src,rows):
    confirm('SELECTION.sha256')
    assert [verify(k) for k in PINS]==json.loads(Path('SOURCES.json').read_text())
    registration.check(rows)
    files=['SELECTION.sha256','registration.py','sheets.py','sealed/candidates.jsonl']
    jrows(files[-1],rows)
    patches={d['id']:field(src[d['spread']],d['box']) for d in rows if d['reason']=='eligible'}
    for who in ['first','second']:
        order=reading_order(rows,who)
        meta=[dict(id=d['id'],sheet=j//N+1,slot=j%N+1,pixel_sha256=sha256(patches[d['id']].tobytes()).hexdigest())
              for j,d in enumerate(order)]
        files.append('sealed/'+who+'-order.jsonl')
        jrows(files[-1],meta)
        for j in range(0,len(meta),N):
            sheet=Image.new('RGB',(8*252,10*132),'white')
            draw=ImageDraw.Draw(sheet)
            for cell in meta[j:j+N]:
                i=cell['slot']-1
                x,y=i%8*252,i//8*132
                thumb=patches[cell['id']].resize((240,132),Image.Resampling.NEAREST)
                sheet.paste(thumb,(x+12,y))
                draw.text((x+1,y+53),f"{i+1:02}",fill='#274469',font_size=19)
            files.append(f'{who}/s{1+j//N:02}.png')
            writecheck(files[-1],encode(sheet))
        print(who,len(order),'done',flush=True)
    commit('READING.sha256',files)
if __name__=='__main__':
    src={n:Image.open(f'sources/1873-{n:03}.png') for n in (2,3)}
    arr={n:geometry.luma(v) for n,v in src.items()}
    make(src,registration.register(arr))
