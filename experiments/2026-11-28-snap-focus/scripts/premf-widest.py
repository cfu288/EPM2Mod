# premf-widest.py: every live-view label of Preset MF over the row values, f/1.2-f/22 in sixth stops and 7-300 mm,
# with the integer arithmetic of gen/snap-focus/snap.s (HCM, NS); prints the longest. Research code (design.md 5.10).
import math
NT=[10,11,13,14,16,18,20,22,25,28,32,35,40,45,50,56,63,71,80,90,100,110,130,140,160,180,200,220,250,290,320]
CM={'1m':100,'1.5m':150,'2m':200,'2.5m':250,'3.5m':350,'5m':500,'INF':10000,'H':0}
def HCM(f,av):
    k=min((av*3+128)>>8,30); return f*f*1000//(15*NT[k])
def NS(cm):
    m,t=divmod((cm+5)//10,10)
    if m<10: return "%d.%d"%(m,t)
    return "%d"%(m+(1 if t>=5 else 0))
out=set()
fnums=[1.2*2**(i/6) for i in range(0,60) if 1.2*2**(i/6)<=22.01]
for f in range(7,301):
  for N in fnums:
    av=int(round(math.log2(N*N)*256))
    H=HCM(f,av)
    for lab,cm in CM.items():
      if lab=='H':
        out.add("PreMF H %sm %sm+"%(NS(H),NS(H//2))); continue
      if H==0: out.add("PreMF %s"%lab); continue
      s=cm*10//10; near=H*s//(H+s)
      if s>=H: out.add("PreMF %s %sm+"%(lab,NS(near))); continue
      far=H*s//(H-s)
      if far>=10000: out.add("PreMF %s %sm+"%(lab,NS(near)))
      else: out.add("PreMF %s %s-%sm"%(lab,NS(near),NS(far)))
out|={"PreMF: no lens","PreMF: lens not supported"}
L=sorted(out,key=len,reverse=True)
print(len(out)); print(L[:8])
import re
# a width upper bound: every digit made '8' among the longest of each format
