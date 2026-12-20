"""Read-only reproducibility checks. Do not supply reference files to a verifier."""
from collections import Counter, defaultdict
from hashlib import sha256,sha1
from pathlib import Path
from itertools import combinations
import json,re,sys
import numpy as np
from PIL import Image
import registration,matching,geometry

PINS={
 'SELECTION.sha256':'8087917e4a048de2e287613abba9b297d7e3d2022a7e307bb4929f434b1ed5c4',
 'READING.sha256':'9ead22315aaa6965a4eef94aa55e2c7802456bf76f17dd422db9eb8c9da99144',
 'FIRST.sha256':'61ae8b63d1fa0707baa64fca6d09b748802de95f78b86e5f3acf68bb37da3e5f',
 'SECOND.sha256':'20aa6817d27da9b7edb74f7220c58fe8eea3c0e473db3f70f1f4c69d1f29a1e9',
 'REFERENCE.sha256':'0efcab0795408c59a146874333f68879ccb94e7868027c21988cb8865f08e6a2',
 'VIEWS.sha256':'dce205c87785f2606136917f3299ddcb26cece4e2fae6c21921c43eb1b0016dc'}
def load(path):
    return [json.loads(s) for s in Path(path).read_text(encoding='utf-8').splitlines()]
def hashstr(s):
    return sha256(s.encode('ascii')).hexdigest()
def verify_digests():
    for name,pin in PINS.items():
        b=Path(name).read_bytes()
        assert sha256(b).hexdigest()==pin,name
        for line in b.decode().splitlines():
            expected,path=line.split('  ',1)
            assert sha256(Path(path).read_bytes()).hexdigest()==expected,path
def source_pixels():
    sources={}
    for index,src in enumerate(json.loads(Path('SOURCES.json').read_text()),2):
        p=Path('sources')/src['name']
        raw=p.read_bytes()
        assert len(raw)==src['bytes'] and sha256(raw).hexdigest()==src['sha256']
        assert sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==src['git_blob']
        assert src['name']==f'1873-{index:03}.png'
        assert src['source'].endswith('/'+src['name'])
        with Image.open(p) as im:
            assert im.mode=='RGBA'
            a=np.array(im)
            assert (a[:,:,3]==255).all()
            sources[index]=a
    return sources
def native(src,d):
    x,y,r,b=d['box']
    assert r-x==56 and b-y==32
    assert 0<=x<r<=src.shape[1] and 0<=y<b<=src.shape[0]
    a=np.full((44,80,4),255,dtype='uint8')
    a[6:38,12:68]=src[y:b,x:r]
    return a
def independent_width(pixels):
    clip=pixels[6:38,12:68]
    a=np.array(Image.fromarray(clip).convert('L')).astype(float)
    m=a<np.percentile(a,[4,82]).mean()
    local=np.lib.stride_tricks.sliding_window_view(np.pad(m,1),(3,3)).sum(axis=(2,3))
    y,x=np.where(m & (local>=4))
    return int(x.max()-x.min()+1),int(y.max()-y.min()+1)
def replay(show):
    if not __debug__:raise RuntimeError('Use Python without -O')
    verify_digests()
    src=source_pixels()
    all_slots=load('sealed/candidates.jsonl')
    expected={(m,d,c) for m in range(5,13) for d in range(1,29) for c in (1,2,3,4,5,6,9,10,11)}
    assert len(expected)==len(all_slots)==2016
    assert {(r['month'],r['day'],r['column']) for r in all_slots}==expected
    assert registration.register({k:np.asarray(Image.fromarray(v).convert('L')) for k,v in src.items()})==all_slots
    eligible={r['id']:r for r in all_slots if r['reason']=='eligible'}
    assert len(eligible)==sum(r['reason']=='eligible' for r in all_slots)
    for n in (2,3):
        boxes=sorted(tuple(r['box']) for r in eligible.values() if r['spread']==n)
        for i,(x,y,p,q) in enumerate(boxes):
            for u,v,j,k in boxes[i+1:]:
                if u>=p:break
                assert v>=q or y>=k
    seeds=json.loads(Path('sealed/seeds.json').read_text())
    def index(k,who):return hashstr(seeds[who]+'|'+k)
    refs={}
    for who in ('first','second'):
        meta=load(f'sealed/{who}-order.jsonl')
        assert [d['id'] for d in meta]==sorted(eligible,key=lambda k:index(k,who))
        assert len({d['id'] for d in meta})==len(eligible)
        ref={}
        for start in range(0,len(meta),80):
            i=start//80+1
            with Image.open(f'{who}/s{i:02}.png') as im:
                assert im.size==(2016,1320)
                sheet=np.asarray(im)
            labels=Path(f'{who}-readings/s{i:02}.txt').read_text().split()
            cells=meta[start:start+80]
            assert len(labels)==len(cells)
            for pos,(rec,t) in enumerate(zip(cells,labels)):
                key=rec['id']
                d=eligible[key]
                a=native(src[d['spread']],d)
                assert rec['sheet']==i and rec['slot']==pos+1
                assert sha256(a.tobytes()).hexdigest()==rec['pixel_sha256']
                x=(pos%8)*252+48
                y=(pos//8)*132+18
                assert np.array_equal(sheet[y:y+96,x:x+168],np.repeat(np.repeat(a[6:38,12:68,:3],3,axis=0),3,axis=1))
                ref[key]=t
        refs[who]=ref
    readings=load('sealed/all-readings.jsonl')
    assert len(readings)==len(all_slots)
    totals=Counter()
    classes=defaultdict(lambda:[Counter(),Counter()])
    for slot,row in zip(all_slots,readings):
        assert all(row[k]==v for k,v in slot.items())
        decision=slot['reason']
        if decision=='eligible':
            a,b=(refs[k][row['id']] for k in ('first','second'))
            assert (a,b)==(row['first'],row['second'])
            if '!' in (a+b) or '?' in (a+b):decision='flagged'
            elif a!=b:decision='disagree'
            else:decision='agree'
            if decision=='agree' and re.fullmatch('(?:·[0-9]{3}|[0-9]{2}·[0-9])',a):
                classes[a.replace('·','')][a.index('·')//2][row['width']]+=1
        assert row['decision']==decision
        totals[decision]+=1
    m=load('sealed/matched.jsonl')
    assert list(matching.pairs(readings))==m
    assert len(m)==sum(min(sum(left.values()),sum(right.values())) for left,right in classes.values())
    assert sum(p['same_width'] for p in m)==sum(sum((left&right).values()) for left,right in classes.values())
    paired=[p[k] for p in m for k in ('leading','internal')]
    assert len(set(paired))==len(paired)
    lookup={k:index(k,'opaque')[:32] for k in paired}
    order=Path('order.txt').read_text().splitlines()
    assert [lookup[k] for k in sorted(paired,key=lambda k:index(k,'predictions'))]==order
    assert all(re.fullmatch('[0-9a-f]{32}',key) for key in order)
    assert len(set(order))==len(order)
    assert set(Path('views').iterdir())=={Path('views',uid+'.png') for uid in order}
    keyrows=load('sealed/key.jsonl')
    skeletons=load('digits.jsonl')
    assert [k['id'] for k in keyrows]==order
    assert [k['id'] for k in skeletons]==order
    keyed={r['id']:r for r in keyrows}
    for item,s in zip(keyrows,skeletons):
        d=eligible[item['source_id']]
        assert lookup[d['id']]==item['id']
        assert item['text']==refs['first'][d['id']]==refs['second'][d['id']]
        assert s==dict(id=item['id'],digits=item['text'].replace('·',''))
        assert re.fullmatch('[0-9]{3}',s['digits'])
        assert all(d[k]==item[k] for k in ('page','spread','month','day','column','box','width','height'))
        with Image.open(Path('views',item['id']+'.png')) as im:
            assert im.mode=='RGBA' and im.size==(80,44) and not im.info
            pixels=np.array(im)
        assert np.array_equal(pixels,native(src[d['spread']],d))
        assert independent_width(pixels)==(item['width'],item['height'])
    pairs=load('sealed/pairs.jsonl')
    assert pairs==[dict(p,leading=lookup[p['leading']],internal=lookup[p['internal']]) for p in m]
    for pair in pairs:
        l,r=keyed[pair['leading']],keyed[pair['internal']]
        s=pair['digits']
        assert l['text']=='·'+s and r['text']==s[:2]+'·'+s[2:]
        assert pair['width_difference']==abs(l['width']-r['width'])
        assert pair['height_difference']==abs(l['height']-r['height'])
        assert pair['same_width']==(l['width']==r['width'])
        assert pair['same_page']==(l['page']==r['page'])
    if show:
        print('Screen',dict(totals))
        print('Pairs',len(pairs),'unique skeletons',len({p['digits'] for p in pairs}))
        print('Same width',sum(p['same_width'] for p in pairs),'also same page',sum(p['same_width'] and p['same_page'] for p in pairs))
        print('Measured width differences',dict(Counter(p['width_difference'] for p in pairs)))
    print('Verified all commitments, source positions, disjointness, sheet pixels, references, matching, native images, opaque order and skeletons.')
if __name__=='__main__':replay('--post-freeze-summary' in sys.argv)
