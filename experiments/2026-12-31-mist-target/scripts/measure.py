"""Light that a real filter adds, by distance from the nearest light: photo with the filter minus the photo without it, after alignment."""
import numpy as np
from PIL import Image
def load(n): return np.asarray(Image.open(n+".jpg").convert("RGB")).astype(float)
def Y(a): return a@[.299,.587,.114]
def shift(a,b):
    f=lambda x:np.fft.fft2((x-x.mean())*np.outer(np.hanning(x.shape[0]),np.hanning(x.shape[1]))); c=f(a)*np.conj(f(b)); c=np.fft.ifft2(c/(abs(c)+1e-9)).real
    p=np.unravel_index(c.argmax(),c.shape); return tuple(int(q-s if q>s//2 else q) for q,s in zip(p,c.shape)),c.max()
def dist(m,n=160):
    d=np.full(m.shape,999.); cur=m.copy(); d[cur]=0
    for k in range(1,n):
        g=cur.copy(); g[1:]|=cur[:-1]; g[:-1]|=cur[1:]
        if k%2 or 1: g[:,1:]|=cur[:,:-1]; g[:,:-1]|=cur[:,1:]
        if k%5 in(1,3): g[1:,1:]|=cur[:-1,:-1]; g[:-1,:-1]|=cur[1:,1:]; g[1:,:-1]|=cur[:-1,1:]; g[:-1,1:]|=cur[1:,:-1]
        d[g&~cur]=k; cur=g
    return d
B=[(3,6),(6,10),(10,16),(16,25),(25,40),(40,60),(60,90),(90,150)]
print("distance as % of the picture width; median change of brightness (0-255) where the photo without a filter is dark (<60)")
for a,fs in (("lan_no",("lan_bpm","lan_gg","lan_cb")),("r1_no",("r1_gg1",)),("r2_no",("r2_gg1",)),("r3_no",("r3_gg1",)),("kf_no",("kf_12",))):
    A=load(a); ya=Y(A); W=ya.shape[1]
    for f in fs:
        F=load(f); (dy,dx),q=shift(ya,Y(F)); F=np.roll(F,(dy,dx),(0,1)); yf=Y(F); m=(ya>215)|(yf>215); d=dist(m); e=np.zeros_like(m); e[30:-30,30:-30]=1; r=[]
        for lo,hi in B:
            s=(d>=lo)&(d<hi)&(ya<60)&e; r.append("%4.1f%%:%+5.1f(%3.0f,%3.0f,%3.0f)"%(100*(lo+hi)/2/W,np.median((yf-ya)[s]),*np.median((F-A)[s],0)) if s.sum()>300 else "    -    ")
        b=(ya>90)&(ya<190)&(d>8)&e; print(f"{f:8} shift {dy,dx} match {q:.2f} mid tones {np.median((yf-ya)[b]):+.1f} |"," ".join(r))
