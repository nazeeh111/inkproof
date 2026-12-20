"""Ruling and pitch estimates from aggregate strips on the sealed spreads."""
from collections import Counter
from geometry import measure
import numpy as np
# Estimated x at the division between the three leading columns and the next group.
# y pairs give first and last expected centres for the three projected bands.
ANCHORS=[
 ([863,853],[(706,1735),(710,1739),(715,1744)]),
 ([849,849],[(2073,3100),(2076,3102),(2080,3105)]),
 ([731,726],[(728,1754),(729,1756),(733,1760)]),
 ([720,715],[(2095,3126),(2099,3129),(2103,3133)]),
 ([866,847],[(710,1737),(712,1742),(719,1746)]),
 ([839,834],[(2041,3069),(2041,3068),(2046,3071)]),
 ([719,713],[(734,1757),(735,1759),(739,1761)]),
 ([709,695],[(2048,3076),(2051,3079),(2056,3081)])]
HD=[-288,-192,-96,0,70,140,211,281,352,422,492,562]
def rule(a,expected,y):
    # Pick a vertical ruling within a narrow window along a local strip.
    x0=int(round(expected))
    v=a[y-64:y+64,x0-14:x0+15].astype(float)
    z=np.clip(195.-v,0,90).mean(0)
    score=np.convolve(z,[.12,.3,.7,1,.7,.3,.12],mode='same')-1.05*np.abs(np.arange(-14,15))**1.5
    return x0+int(np.argmax(score))-14
def positions(j,a):
    half=(j//2)%2
    pid=20+j//2
    off=2865*half
    (x1,x2),bands=ANCHORS[j]
    for day in range(28):
        s=day/27
        x=off+(1-s)*x1+s*x2
        yref=int(round((1-s)*bands[1][0]+s*bands[1][1]))
        boundaries=[rule(a,x+dx,yref) for dx in HD]
        for k,(group,cols) in enumerate(zip(bands,[(0,1,2),(3,4,5),(8,9,10)])):
            yc=int(round((1-s)*group[0]+s*group[1]))
            q=a[yc-25:yc+26,boundaries[cols[0]]+5:boundaries[cols[-1]+1]-5]
            dy=np.arange(-25,26)
            v=np.clip(197-q.astype(float),0,100).sum(1)
            # Maximise dark support near one row under the known row pitch.
            fy=np.convolve(v,np.maximum(0.0,1-(dy/16)**2),mode='same')
            sh=int(np.argmax(fy[19:32])-6)
            y=yc+sh
            for slot,c in enumerate(cols):
                pad_l=6 if c in [3,8] else 4
                pad_r=6 if c+1 in [3,8,11] else 4
                cell=(boundaries[c]+pad_l,y-18,boundaries[c+1]-pad_r,y+18)
                name=f'm{j+5:02}-d{day+1:02}-c{c+1:02}'
                details=measure(a,cell)
                yield dict(id=name,spread=2+j//4,page=pid,month=j+5,day=day+1,
                           column=c+1,cell=list(cell),**details)
def register(arr):
    return [d for j in range(8) for d in positions(j,arr[2+j//4])]
def check(rows):
    assert len(rows)==2016
    assert len({r['id'] for r in rows})==len(rows)
    for n in (2,3):
        valid=[r for r in rows if r['spread']==n and r['reason']=='eligible']
        for i,row in enumerate(valid):
            x0,y0,x1,y1=row['box']
            assert (x1-x0,y1-y0)==(56,32)
            for other in valid[i+1:]:
                a,b,c,d=other['box']
                assert x1<=a or c<=x0 or y1<=b or d<=y0,(row,other)
    print(Counter(d['reason'] for d in rows))
    for month in range(5,13):
        use=[d for d in rows if d['month']==month and d['reason']=='eligible']
        print(month,len(use),sorted(Counter(d['column'] for d in use).items()))
