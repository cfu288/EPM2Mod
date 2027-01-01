"""Night scene made from numbers (no photo): no edit, the red halo of today, the new glow."""
import sys; import numpy as np
from PIL import Image, ImageDraw, ImageFont
W,H,w,h=1600,1200,160,120
def scene():
    f=np.zeros((H,W,3)); yy,xx=np.mgrid[0:H,0:W].astype(float)
    f+=np.array([.004,.006,.014])*(1.6-yy/H)[...,None]
    rng=np.random.default_rng(3)
    # houses
    x=0
    while x<W:
        bw=int(rng.integers(130,240)); top=int(rng.integers(330,560)); f[top:840,x:x+bw]=np.array([.012,.011,.012])*rng.uniform(.7,1.6)
        for wy in range(top+30,800,75):
            for wx in range(x+18,x+bw-40,52):
                if rng.random()<.3: f[wy:wy+42,wx:wx+28]=np.array([1.,.62,.26])*rng.choice([.12,.25,.5])
        x+=bw
    f[840:]=np.array([.02,.02,.022])*(1+.5*(yy[840:]-840)/360)[...,None]
    lamps=[(190,300,26,(40,34,27)),(470,300,26,(46,22,5)),(740,420,20,(40,1.6,1.0)),(740,480,20,(8,4.4,.3)),(740,540,20,(1.2,30,9)),(1010,300,24,(2.2,5,46)),(1290,300,24,(30,2.5,30)),(1450,620,9,(40,34,27)),(1400,620,9,(40,34,27)),(1230,680,8,(38,1.5,1)),(1190,680,8,(38,1.5,1))]
    for cx,cy,r,c in lamps:
        d=np.hypot(xx-cx,yy-cy); c=np.array(c)
        disc=np.clip((r-d)/3+.5,0,1); 
        f+=c*(disc[...,None]+ .012*np.exp(-np.maximum(d-r,0)/7)[...,None])       # the lamp, and the small blur of a lens
        gl=np.exp(-((xx-cx)/ (r*1.8))**2)*np.clip((yy-850)/60,0,1)*np.exp(-np.maximum(yy-850,0)/200); f+=c*.006*gl[...,None]
    # a neon sign: a colored light that is not clipped to white
    f[600:612,250:560]=[.05,.9,.8]; f[660:672,250:560]=[.05,.9,.8]; f[600:672,250:262]=[.05,.9,.8]; f[600:672,548:560]=[.05,.9,.8]
    return f
def camera(f):
    x=1-np.exp(-2.2*np.clip(f,0,1)); x/=1-np.exp(-2.2)          # the sensor clips, then a tone curve
    return np.rint(255*np.clip(x,0,1)**(1/2.0))
M=np.array([[.299,.587,.114],[-.168736,-.331264,.5],[.5,-.418688,-.081312]])
ycc=lambda r:(r@M.T)+[0,128,128]
rgb=lambda y:np.clip(np.rint((y-[0,128,128])@np.linalg.inv(M).T),0,255).astype(np.uint8)
def small(y): return np.clip(np.rint(y.reshape(h,H//h,w,W//w,3).mean((1,3))),0,255).astype(int)
def big(s):
    return np.stack([np.asarray(Image.fromarray(s[...,k].astype(np.float32)).resize((W,H),Image.BILINEAR)) for k in range(3)],2)
def red(s):
    y=s[...,0]; top=y.max(); src=np.clip(2*(y-max(150,3*top>>2)),0,160); a=src<<8
    for ax in (1,0):
        a=np.moveaxis(a,ax,0).copy()
        for o in (range(len(a)),range(len(a)-1,-1,-1)):
            l=np.zeros_like(a[0])
            for i in o: l=l+(a[i]-l>>1); a[i]=l
        a=np.moveaxis(a,0,ax)
    g=np.clip(3*((a>>8)-src),0,160); return np.stack([g,128-(7*g>>4),128+(3*g>>2)],2)
def smooth(a,shift,rest):
    """bytes there and back along both axes; the running value has 8 more bits"""
    for ax in (1,0):
        a=np.moveaxis(a,ax,0).copy()
        for o in (range(len(a)),range(len(a)-1,-1,-1)):
            l=np.full_like(a[0],(rest<<8)+128)
            for i in o: l=l+((a[i]<<8)+128-l>>shift); a[i]=l>>8
        a=np.moveaxis(a,0,ax)
    return a
def light(s):
    y,b,r=s[...,0],s[...,1]-128,s[...,2]-128
    R=y+(45*r>>5); B=y+(57*b>>5); G=y-(11*b+23*r>>5)
    return np.minimum(255,np.maximum(R,np.maximum(G,B)))
def excess(b,r): return np.maximum(45*r,np.maximum(57*b,-(11*b+23*r)))>>5   # max(R,G,B) - Y of a color
def smooth16(a,shift):
    for ax in (1,0):
        a=np.moveaxis(a,ax,0).copy()
        for o in (range(len(a)),range(len(a)-1,-1,-1)):
            l=np.zeros_like(a[0])
            for i in o: l=l+((a[i]<<8)-l>>shift); a[i]=l+128>>8   # 8 more bits: rounding alone tints a white glow
        a=np.moveaxis(a,0,ax)
    return a
def new(s,top=230,few=380,sat=28):
    y,b,r=s[...,0],s[...,1]-128,s[...,2]-128
    v=np.minimum(255,y+(excess(b,r)>>1)); hi=int(v.max())     # a strong color alone is not a light
    start=max(180,7*hi>>3); m=np.clip(8*(v-start),0,255); n=int((m>0).sum())
    A=m<<7
    for z in (2,1): A=smooth16(A,z)
    # the color of a light: that of the pixels in its glow; the edge of a clipped lamp counts far more than its white middle
    k=np.minimum(127,np.maximum(abs(b)+abs(r)-sat,0))*np.minimum(A>>3,255)>>7
    k=k+(m>>7)
    K,U,V=k<<7,b*k,r*k
    for z in (2,1): K,U,V=(smooth16(c,z) for c in (K,U,V))
    t=top*few//(few+n)                                      # large bright areas give less
    g=t*np.maximum(A-(np.maximum(2*m-255,0)<<7),0)//(A+6144)
    d=np.maximum(np.maximum(K,1),(abs(U)+abs(V))*13>>3)
    U,V=((c*g+128*d+(d>>1))//d for c in (U,V))              # Cb and Cr, rounded
    new.info=(start,n,t)
    return np.stack([np.clip(g-excess(U-128,V-128),0,255),U,V],2)
def add(y,layer,weight): return y+weight/256*(big(layer)-[0,128,128])
if __name__=="__main__":
    y=ycc(camera(scene())); s=small(y)
    v=[("no edit",rgb(y)),("today: red, 7",rgb(add(y,red(s),252)))]
    for a in sys.argv[1:]:
        sh,g,bo,cut,wt=a.split(","); v.append((f"shifts {sh} gain {g} boost {bo} cut {cut} w {wt}",rgb(add(y,new(s,tuple(map(int,sh)),int(g),int(bo),int(cut)),int(wt)))))
    n=len(v); S=Image.new("RGB",(810*2,630*((n+1)//2)),(20,20,20)); d=ImageDraw.Draw(S); F=ImageFont.load_default(20)
    for i,(t,p) in enumerate(v):
        S.paste(Image.fromarray(p).resize((800,600),Image.LANCZOS),(810*(i%2),630*(i//2)+28)); d.text((810*(i%2)+6,630*(i//2)+2),t,(230,230,230),F)
    S.save("try.png")
