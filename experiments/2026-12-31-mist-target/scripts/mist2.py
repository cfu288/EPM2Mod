"""A wider, stronger and rounder Mist than glow.new: three equal smoothing passes in place of a wide and a narrow one (one pass has the
shape of a diamond, several come near a round bell), on two widths that are added: a core and a wide veil."""
from glow import *
def sm(a,zs):
    for z in zs: a=smooth16(a,z)
    return a
def mist(s,top=230,few=380,sat=28,core=(1,1,1),veil=(2,2,2),share=3,half=3000):
    y,b,r=s[...,0],s[...,1]-128,s[...,2]-128
    v=np.minimum(255,y+(excess(b,r)>>1)); hi=int(v.max())
    start=max(180,7*hi>>3); m=np.clip(8*(v-start),0,255); n=int((m>0).sum())
    N=sm(m<<7,core); V=sm(N,veil)
    k=np.minimum(127,np.maximum(abs(b)+abs(r)-sat,0))*np.minimum(N>>3,255)>>7
    k=k+(m>>7)
    K,U,Q=(sm(sm(c,core),veil) for c in (k<<7,b*k,r*k))
    A=N//4+share*V
    t=top*few//(few+n)
    g=t*np.maximum(A-(np.maximum(2*m-255,0)<<7),0)//(A+half)
    d=np.maximum(np.maximum(K,1),(abs(U)+abs(Q))*13>>3)
    U,Q=((c*g+128*d+(d>>1))//d for c in (U,Q))
    mist.info=(start,n,t)
    return np.stack([np.clip(g-excess(U-128,Q-128),0,255),U,Q],2)
