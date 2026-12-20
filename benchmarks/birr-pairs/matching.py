"""Deterministic private matching after both literal readings are frozen."""
from collections import defaultdict
from hashlib import sha256
import re
def pairs(rows):
    groups=defaultdict(lambda:[[],[]])
    for row in rows:
        if row['reason']!='eligible':continue
        a,b=row['first'],row['second']
        if a!=b or not re.fullmatch('(?:·[0-9]{3}|[0-9]{2}·[0-9])',a):continue
        groups[a.replace('·','')][int(a[0]!='·')].append(row)
    seen=set()
    for digits,(leading,internal) in sorted(groups.items()):
        edges=[]
        for l in leading:
            for r in internal:
                key=(abs(l['width']-r['width']), l['page']!=r['page'],
                     abs(l['height']-r['height']),
                     sha256(('birr-pair-1|'+l['id']+'|'+r['id']).encode()).hexdigest())
                edges.append((key,l,r))
        count=0
        for score,l,r in sorted(edges,key=lambda e:e[0]):
            if l['id'] in seen or r['id'] in seen:continue
            seen.update([l['id'],r['id']])
            count+=1
            yield dict(digits=digits,leading=l['id'],internal=r['id'],same_width=score[0]==0,
                       same_page=not score[1],width_difference=score[0],height_difference=score[2])
        assert count==min(len(leading),len(internal))
