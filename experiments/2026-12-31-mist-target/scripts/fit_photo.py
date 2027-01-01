"""Fit Mist to a photo through a real filter: put Mist on the photo without the filter and compare the light added, by distance."""
import itertools
from measure import *
from PIL import ImageDraw,ImageFont
M=np.array([[.299,.587,.114],[-.1687,-.3313,.5],[.5,-.4187,-.0813]]); I=np.linalg.inv(M)
def blur(a,al):
    a=a.copy()
    for ax in (0,1):
        a=np.moveaxis(a,ax,0).copy()
        for o in (range(1,len(a)),range(len(a)-2,-1,-1)):
            for i in o: j=i-o.step; a[i]=a[j]+(a[i]-a[j])*al
        a=np.moveaxis(a,0,ax)
    return a
def parts(rgb,passes,start,n=160):
    h=round(n*rgb.shape[0]/rgb.shape[1]); s=np.asarray(Image.fromarray(rgb.astype(np.uint8)).resize((n,h),Image.BOX)).astype(float); v=s.max(2); m=np.clip((v-start)/(255-start),0,1)
    c=s/np.maximum(v,1)[...,None]                        # the color of the light itself, its strongest channel = 1
    def S(a):
        for p in passes: a=blur(a,p)
        return a
    return S(m),np.stack([S(m*c[...,k]) for k in range(3)],2),m
def up(a,W,H): return np.stack([np.asarray(Image.fromarray(a[...,k].astype(np.float32)).resize((W,H),Image.BILINEAR)) for k in range(3)],2)
def mist(rgb,core,veil,start,half,share,sat,top):
    A,C,m=parts(rgb,core,start); V,D,_=parts(rgb,veil,start); T=A+share*V; hue=(C+share*D)/np.maximum(T,1e-4)[...,None]; hue=np.maximum(hue,1e-3)**sat
    return up(top*(T/(T+half))[...,None]*hue,rgb.shape[1],rgb.shape[0])
def put(rgb,g): return np.clip(rgb+g*(1-rgb/255),0,255)   # light on light: a bright place gains less
if __name__=="__main__":
    A=load("lan_no"); ya=Y(A); F=np.roll(load("lan_bpm"),(1,0),(0,1)); W=ya.shape[1]; m=(ya>215)|(Y(F)>215); d=dist(m); e=np.zeros_like(m); e[30:-30,30:-30]=1
    sel=[(d>=lo)&(d<hi)&(ya<60)&e for lo,hi in B]; prof=lambda P:np.array([np.median((P-A)[s],0) for s in sel]); T=prof(F); R=[]
    for core,veil,start in itertools.product(((.5,),(.625,.625),(.4,.4)),((.25,.25),(.18,.18),(.12,.12)),(180,220)):
        P0=(parts(A,core,start),parts(A,veil,start))
        for share,half,sat in itertools.product((.2,.5,1.),(.5,1.5,4.),(1.,2.,3.)):
            (a,c,_),(v,dd,_)=P0; t=a+share*v; hue=np.maximum((c+share*dd)/np.maximum(t,1e-4)[...,None],1e-3)**sat; g=up((t/(t+half))[...,None]*hue,W,A.shape[0])*(1-A/255); p=np.array([np.median(g[s],0) for s in sel])
            top=(p*T).sum()/(p*p).sum(); R.append((abs(top*p-T).mean(),core,veil,start,half,share,sat,top))
    R.sort(key=lambda r:r[0]); [print("mean error %.2f"%r[0],r[1:7],"top %.0f"%r[7]) for r in R[:4]]; q=R[0][1:]
    print("dist %  "," ".join("%14.1f"%(100*(lo+hi)/2/W) for lo,hi in B)); print("filter  "," ".join("(%3.0f,%3.0f,%3.0f) "%tuple(x) for x in T)); hi_=put(A,mist(A,*q)); print("Mist    "," ".join("(%3.0f,%3.0f,%3.0f) "%tuple(x) for x in prof(hi_)))
    lo_=put(A,mist(A,*q[:-1],q[-1]/2)); K=put(load("r3_no"),mist(load("r3_no"),*q)); K2=put(load("r1_no"),mist(load("r1_no"),*q))
    S=Image.new("RGB",(1008*2,600*3),(20,20,20)); dr=ImageDraw.Draw(S)
    for i,(t,p) in enumerate((("No filter",A),("Real Black Pro-Mist 1/4",F),("Mist High, fitted",hi_),("Mist Low = half",lo_),("Mist High on another photo (street)",K),("Mist High on another photo (jeep)",K2))):
        im=Image.fromarray(p.astype(np.uint8)); im=im.crop((300,60,1100,520)) if i<4 else im; im=im.resize((1000,int(1000*im.height/im.width)),Image.LANCZOS).crop((0,0,1000,565)); S.paste(im,(1008*(i%2),600*(i//2)+32)); dr.text((1008*(i%2)+4,600*(i//2)+2),t,(235,235,235),ImageFont.load_default(24))
    S.save("fit.png")
