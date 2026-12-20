"""Write-once reference reader locks and sealed pairing. Do not expose key files to a verifier."""
from collections import Counter
from pathlib import Path
from hashlib import sha256
import json,sys
from sheets import confirm,commit,jrows,read_seeds,rng
from matching import pairs
def lines(path):return [json.loads(s) for s in Path(path).read_text().splitlines()]
def reader(who):
    assert who in ('first','second')
    confirm('READING.sha256')
    order=lines('sealed/'+who+'-order.jsonl')
    counts=Counter(d['sheet'] for d in order)
    root=Path(who+'-readings')
    files=[root/f's{idx:02}.txt' for idx in sorted(counts)]
    assert set(root.glob('*.txt'))==set(files)
    result={}
    for idx,path in enumerate(files,1):
        data=path.read_text().split()
        if len(data)!=counts[idx]:raise ValueError(f'{path}: expected {counts[idx]} got {len(data)}')
        for pos,d in enumerate((d for d in order if d['sheet']==idx),1):
            assert pos==d['slot']
            result[d['id']]=data[pos-1]
    assert len(result)==len(order)
    return files,result
def lock(who):
    files,raw=reader(who)
    commit(f'{who.upper()}.sha256',files)
    print(who,'sheets',len(files),'positions',len(raw))
def adjudicate():
    confirm('SELECTION.sha256')
    confirm('READING.sha256')
    for fn in ('FIRST.sha256','SECOND.sha256'):confirm(fn)
    refs={name:reader(name)[1] for name in ('first','second')}
    rows=lines('sealed/candidates.jsonl')
    decisions=Counter()
    for row in rows:
        status=row['reason']
        if status=='eligible':
            row.update({w:r[row['id']] for w,r in refs.items()})
            a,b=row['first'],row['second']
            status=('flagged' if set('!?') & set(a+b) else ('agree' if a==b else 'disagree'))
        row['decision']=status
        decisions[status]+=1
    pairs_result=list(pairs(rows))
    used=[d[s] for d in pairs_result for s in ('leading','internal')]
    assert len(set(used))==len(used)
    manifest=['SELECTION.sha256','READING.sha256','FIRST.sha256','SECOND.sha256','seal.py']
    for k,v in [('all-readings',rows),('matched',pairs_result)]:
        manifest.append('sealed/'+k+'.jsonl')
        jrows(manifest[-1],v)
    commit('REFERENCE.sha256',manifest)
    print('disposition',dict(decisions))
    print('pairs',len(pairs_result),'same width',sum(p['same_width'] for p in pairs_result),
          'same width and page',sum(p['same_width'] and p['same_page'] for p in pairs_result),
          'different skeletons',len(set(p['digits'] for p in pairs_result)))
if __name__=='__main__':
    if sys.argv[1]=='adjudicate':adjudicate()
    else:lock(sys.argv[1])
