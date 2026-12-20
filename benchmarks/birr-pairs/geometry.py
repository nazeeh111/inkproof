"""Selection of uninterrupted source rectangles. No character decoding."""
import numpy as np
from PIL import Image
INNER=(56,32)
OUTER=(80,44)
def luma(image):
    return np.asarray(image.convert('L'))
def support(a):
    lo,hi=np.percentile(a,[4,82],method='linear')
    mask=2*a.astype(np.int16)<lo+hi
    padded=np.pad(mask,1)
    degree=sum(padded[i:i+a.shape[0],j:j+a.shape[1]].astype(np.int16)
               for i in range(3) for j in range(3) if i!=1 or j!=1)
    y,x=np.nonzero(mask & (degree>=3))
    if len(x)<10:return None
    return (int(x.min()),int(y.min()),int(x.max())+1,int(y.max())+1)
def measure(a, cell):
    left,top,right,bottom=cell
    roi=a[top:bottom,left:right]
    b=support(roi)
    if b is None:return dict(reason='no_support')
    x,y,r,t=b
    w,h=r-x,t-y
    result=dict(ink=[left+x,top+y,left+r,top+t],width=w,height=h)
    if not (36<=w<=54 and 12<=h<=30):
        return dict(result,reason='extent')
    x0=left+(r+x-INNER[0])//2
    y0=top+(t+y-INNER[1])//2
    x1,y1=x0+INNER[0],y0+INNER[1]
    if x0 < left-2 or x1 > right+2 or y0 < top-2 or y1 > bottom+2:
        return dict(result,reason='clearance')
    # Measure width on the common native rectangle, after isolation.
    b2=support(a[y0:y1,x0:x1])
    if b2 is None:return dict(result,reason='no_support_inner')
    x,y,r,t=b2
    if x<1 or y<1 or r>=INNER[0] or t>=INNER[1]:
        return dict(result,reason='boundary')
    return dict(result,box=[x0,y0,x1,y1],width=r-x,height=t-y,reason='eligible')
def field(src,box):
    patch=src.crop(box)
    assert patch.size==INNER
    result=Image.new(src.mode,OUTER,'white')
    result.paste(patch,tuple((o-n)//2 for o,n in zip(OUTER,INNER)))
    return result
