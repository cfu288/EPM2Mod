"""Second fit: the color of a light comes mostly from its colored pixels, and the haze has its own strength."""
import itertools
from fit_photo import *
def lights(rgb,start,pale,n=160):
    h=round(n*rgb.shape[0]/rgb.shape[1]); s=np.asarray(Image.fromarray(rgb.astype(np.uint8)).resize((n,h),Image.BOX)).astype(float); v=s.max(2); m=np.clip((v-start)/(255-start),0,1)
    return m,s/np.maximum(v,1)[...,None],m*(pale+(v-s.min(2))/np.maximum(v,1))
def S(a,ps):
    for p in ps: a=blur(a,p)
    return a
def layer(m,c,w,ps,sat):
    k=S(w,ps); hue=np.stack([S(w*c[...,j],ps) for j in range(3)],2)/np.maximum(k,1e-5)[...,None]; hue=hue/np.maximum(hue.max(2),1e-3)[...,None]; return S(m,ps),np.maximum(hue,1e-3)**sat
def glow(rgb,q):
    core,veil,start,pale,sat,half,t1,t2=q; L=lights(rgb,start,pale); a,h1=layer(*L,core,sat); v,h2=layer(*L,veil,sat); return up((t1*a/(a+half))[...,None]*h1+(t2*v)[...,None]*h2,rgb.shape[1],rgb.shape[0])
if __name__=="__main__":
    A=load("lan_no"); ya=Y(A); F=np.roll(load("lan_bpm"),(1,0),(0,1)); W=ya.shape[1]; m=(ya>215)|(Y(F)>215); d=dist(m); e=np.zeros_like(m); e[30:-30,30:-30]=1
    sel=[(d>=lo)&(d<hi)&(ya<60)&e for lo,hi in B]; T=np.array([np.median((F-A)[s],0) for s in sel]); idx=[np.flatnonzero(s) for s in sel]; room=1-A/255; R=[]
    def prof(g): g=(up(g,W,A.shape[0])*room).reshape(-1,3); return np.array([np.median(g[i],0) for i in idx])
    for start,pale,sat in itertools.product((180,220),(.02,.2),(1,2,3,4)):
        L=lights(A,start,pale); C={c:layer(*L,c,sat) for c in ((.5,),(.4,.4),(.3,.3))}; V={c:layer(*L,c,sat) for c in ((.18,.18),(.12,.12),(.08,.08))}; Vp={c:prof(v[...,None]*h) for c,(v,h) in V.items()}
        for (c,(a,h)),half in itertools.product(C.items(),(.1,.3,1.)):
            p1=prof((a/(a+half))[...,None]*h)
            for vc,p2 in Vp.items():
                X=np.stack([p1.ravel(),p2.ravel()],1); t=np.clip(np.linalg.lstsq(X,T.ravel(),rcond=None)[0],0,None); R.append((abs(X@t-T.ravel()).mean(),c,vc,start,pale,sat,half,*t))
    R.sort(key=lambda r:r[0]); [print("err %.2f"%r[0],r[1:7],"glow %.0f haze %.0f"%r[7:]) for r in R[:4]]; q=R[0][1:]
    got=np.array([np.median((put(A,glow(A,q))-A)[s],0) for s in sel]); print("filter",*["(%d,%d,%d)"%tuple(x) for x in T]); print("Mist  ",*["(%d,%d,%d)"%tuple(x) for x in got])
    half_=q[:-2]+(q[-2]/2,q[-1]/2); S_=Image.new("RGB",(1008*2,600*3),(20,20,20)); dr=ImageDraw.Draw(S_); r1,r3,kf=load("r1_no"),load("r3_no"),load("kf_no")
    for i,(t,p) in enumerate((("Real Black Pro-Mist 1/4",F),("Mist High, second fit",put(A,glow(A,q))),("Street, no filter",r3),("Street, Mist High",put(r3,glow(r3,q))),("Dusk, no filter",kf),("Dusk, Mist High",put(kf,glow(kf,q))))):
        im=Image.fromarray(p.astype(np.uint8)); im=im.crop((300,60,1100,520)) if i<2 else im; im=im.resize((1000,int(1000*im.height/im.width)),Image.LANCZOS).crop((0,0,1000,565)); S_.paste(im,(1008*(i%2),600*(i//2)+32)); dr.text((1008*(i%2)+4,600*(i//2)+2),t,(235,235,235),ImageFont.load_default(24))
    S_.save("fit2.png")
