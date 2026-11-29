# premf-label-columns.py PNG...: the runs of bright columns in the label band (rows 4-43) of live-view screenshots, to
# show the label ends left of the face-priority icon. Run from the repository root. Research code (design.md 5.10).
import sys, types
src=open('emulator/boot/sheet.py').read().split('\nsheet(sys.argv')[0]
m=types.ModuleType('s'); exec(src, m.__dict__); rd=m.rd
def runs(f):
    W,H,rows=rd(f); c=set()
    for y in range(4,44):
        r=rows[y]
        for x in range(W):
            if sum(r[3*x:3*x+3])>450: c.add(x)
    c=sorted(c); out=[]; s=p=c[0]
    for x in c[1:]:
        if x>p+12: out.append((s,p)); s=x
        p=x
    out.append((s,p)); return out
for f in sys.argv[1:]: print(f.split('/')[-2], runs(f)[:4])
