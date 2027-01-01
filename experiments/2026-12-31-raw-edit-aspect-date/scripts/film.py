"""The look of the date: light added in linear light, by the distance to the bars of the digits. The record of 2026-12-31.

    uv run python film.py REFERENCE.png JPEGS      REFERENCE: a photo of a film date (not in git); JPEGS: OUT of probe_run.py. Writes film.png

The camera's version is gen/raw-edit-colors/date.s; date_check.py compares the two. The chosen strength is halo = 1.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw
lin=lambda v:np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
enc=lambda v:np.where(v<=.0031308,v*12.92,1.055*np.clip(v,1e-9,None)**(1/2.4)-.055)
SEG={"0":"abcdef","1":"bc","2":"abged","3":"abgcd","4":"fgbc","5":"afgcd","6":"afgedc","7":"abc","8":"abcdefg","9":"abcdfg"}
def bars(text,h):
    w=h*.53;g=h*.115;x=0;out=[];P=lambda px,py:(px+(h-py)*.07,py)
    for ch in text:
        if ch!=" ":
            L,R,M=x,x+w,h/2
            s={"a":((L+g,0),(R-g,0)),"g":((L+g,M),(R-g,M)),"d":((L+g,h),(R-g,h)),"f":((L,g),(L,M-g)),"b":((R,g),(R,M-g)),"e":((L,M+g),(L,h-g)),"c":((R,M+g),(R,h-g))}
            out+=[(P(*s[k][0]),P(*s[k][1])) for k in SEG[ch]]
        x+=h*1.06
    return out,x-h*.53
CORE=np.array([.95,.55,.22]);EDGE=np.array([.50,.17,.03]);HALO=np.array([.20,.035,.012])
def stamp(img,text,h,right,bottom,halo=1.0,grain=0):
    bs,w=bars(text,h); a=np.asarray(img).astype(np.float32)/255
    x0,y0=max(0,int(right-w-1.3*h)),max(0,int(bottom-2.3*h)); x1,y1=min(img.width,int(right+1.3*h)),min(img.height,int(bottom+1.3*h))
    yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); best=np.full(xx.shape,1e6,np.float32)
    for (ax,ay),(bx,by) in bs:
        ax+=right-w;bx+=right-w;ay+=bottom-h;by+=bottom-h; dx,dy=bx-ax,by-ay
        t=np.clip(((xx-ax)*dx+(yy-ay)*dy)/(dx*dx+dy*dy),0,1); best=np.minimum(best,np.hypot(xx-ax-t*dx,yy-ay-t*dy))
    d=best/h; k=np.exp(-(d/.075)**2.4); e=np.exp(-(d/.125)**2); f=np.exp(-d/.16)*np.clip(1-d/1.2,0,1)**2
    L=k[...,None]*CORE+(e-k).clip(0)[...,None]*EDGE+f[...,None]*HALO*halo
    if grain: L*=1+np.random.default_rng(1).normal(0,grain,L.shape[:2])[...,None]
    a=a.copy(); a[y0:y1,x0:x1]=enc(np.minimum(lin(a[y0:y1,x0:x1])+L,1)); return Image.fromarray((np.clip(a,0,1)*255+.5).astype(np.uint8))
if __name__=="__main__":
    D=sys.argv[2]+"/"; ref=Image.open(sys.argv[1]).convert("RGB")
    B=ref.resize((ref.width*4,ref.height*4),Image.BICUBIC)
    m=stamp(Image.new("RGB",B.size,(140,151,171)),"84  3  9",34*4*.86,247*4-10,56*4-6).resize(ref.size,Image.LANCZOS).resize(B.size,Image.BICUBIC)
    plain=Image.open(D+"1-plain.jpg").convert("RGB"); W,H=plain.size; h=96
    now=Image.open(D+"3-date.jpg").convert("RGB")
    bg=np.zeros((430,1500,3),np.uint8); bg[:,:620]=(200,203,206); bg[:,620:1010]=(118,122,120); bg[:,1010:]=(52,60,50)
    rows=[("Your reference",B),("Mock-up, same date and background",m),("In the camera now",now.crop((W-1500,H-520,W,H))),
      ("Mock-up on the same photo",stamp(plain,"26 11  9",h,W-200,H-200).crop((W-1500,H-520,W,H))),
      ("Mock-up, stronger halation",stamp(plain,"26 11  9",h,W-200,H-200,halo=2.5).crop((W-1500,H-520,W,H))),
      ("Mock-up over light gray, mid gray and dark green",stamp(Image.fromarray(bg),"26 11  9",h,1290,260))]
    s=Image.new("RGB",(1500,sum(r[1].height+30 for r in rows)),(40,40,40)); d=ImageDraw.Draw(s); y=0
    for n,i in rows: d.text((8,y+6),n,fill="white",font_size=18); s.paste(i,(0,y+30)); y+=30+i.height
    s.save("film.png"); print(s.size)
