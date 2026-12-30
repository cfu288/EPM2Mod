import sys
D=sys.argv[1]; o=[]; a=o.append
R,K,S="#d62828","#5b3a1e","#f08c00"; P,G="#8e24aa","#4b5563"
def t(x,y,s,z=17,c="#1c2430",w=400,an="start"): a(f'<text x="{x}" y="{y}" font-size="{z}" fill="{c}" font-weight="{w}" text-anchor="{an}">{s}</text>')
def wire(p,c,w=7): a(f'<path d="{p}" fill="none" stroke="#fff" stroke-width="{w+2}" stroke-linejoin="round"/><path d="{p}" fill="none" stroke="{c}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"/>')
t(40,44,"Add the relay",28,w=700)
t(40,72,"Unplug the Pi first. The servo and lamp wires stay where they are. The relay does not use the breadboard.",18,"#4a5568")
# breadboard
bx,by=70,190; cx=lambda n:bx+45+(n-1)*30
a(f'<rect x="{bx}" y="{by}" width="660" height="340" rx="12" fill="#fafafa" stroke="#9aa5b1" stroke-width="2"/>')
top=[by+30+i*28 for i in range(5)]; bot=[by+198+i*28 for i in range(5)]
a(f'<rect x="{bx}" y="{by+158}" width="660" height="22" fill="#e2e6ea"/>'); t(bx+345,by+174,"halves not connected",13,"#4a5568",an="middle")
for n,c,l in((3,R,"+"),(8,K,"−"),(14,S,"signal"),(16,P,""),(18,P,""),(20,G,"")):
    a(f'<rect x="{cx(n)-12}" y="{bot[0]-13}" width="24" height="{bot[4]-bot[0]+26}" rx="8" fill="{c}" opacity=".18"/>')
for n in range(1,21):
    for y in top+bot: a(f'<rect x="{cx(n)-5}" y="{y-5}" width="10" height="10" rx="2" fill="#39424e"/>')
t(bx+480,by-9,"Mini breadboard",17,w=700); t(bx,by+366,"",15)
# pi
px,py=70,690; hx=lambda i:px+75+i*27
a(f'<rect x="{px}" y="{py}" width="690" height="250" rx="16" fill="#1f7a45"/>')
a(f'<rect x="{px+58}" y="{py+12}" width="{20*27+6}" height="60" fill="#15181c"/>')
for i in range(20):
    for r in(0,1): a(f'<circle cx="{hx(i)}" cy="{py+28+r*28}" r="7" fill="#e8c14a"/>')
a(f'<rect x="{px-10}" y="{py+95}" width="85" height="100" rx="4" fill="#c4cad1"/>'); t(px+32,py+140,"microSD",14,an="middle"); t(px+32,py+158,"card",14,an="middle")
for x,w,s in((150,80,"mini HDMI"),(390,62,"USB"),(505,62,"PWR IN")):
    a(f'<rect x="{px+x}" y="{py+215}" width="{w}" height="42" rx="4" fill="#c4cad1"/>'); t(px+x+w/2,py+206,s,14,"#fff",an="middle")
t(px+490,py+162,"Raspberry Pi Zero W",22,"#fff",700,"middle"); t(px+490,py+184,"pins at the top, microSD card on the left",16,"#fff",an="middle")
t(px+hx(0)-px-2,py+92,"pin 1",13,"#fff",an="middle")
# pi wires
for i,n,c in((0,3,R),(2,8,K),(5,14,S)):
    lane={0:590,2:606,5:622}[i]
    wire(f'M{hx(i)} {py+28} V{lane} H{cx(n)} V{bot[4]}',c); a(f'<circle cx="{hx(i)}" cy="{py+28}" r="11" fill="none" stroke="{c}" stroke-width="4"/>')
for i,s,c in((0,"2",R),(2,"6",K),(5,"12",S)):
    a(f'<circle cx="{hx(i)}" cy="{py-18}" r="15" fill="{c}"/>'); t(hx(i),py-12,s,16,"#fff",700,"middle")
t(hx(9)+24,py-12,"edge row: 2, 4, 6 … 20",15,"#1c2430")
# servo wires
sx=900
wire(f'M{cx(3)} {bot[0]} V112 H810 V268 H{sx}',R); wire(f'M{cx(8)} {bot[0]} V134 H845 V240 H{sx}',K); wire(f'M{cx(14)} {bot[0]} V156 H780 V296 H{sx}',S)
a(f'<rect x="{sx-8}" y="222" width="62" height="92" rx="5" fill="#22262b"/>'); t(sx+23,208,"servo plug",14,an="middle")
for y,c in((240,K),(268,R),(296,S)): wire(f'M{sx+54} {y} H{sx+120}',c)
a(f'<rect x="{sx+120}" y="205" width="170" height="125" rx="8" fill="#2f6fd0"/><circle cx="{sx+250}" cy="267" r="30" fill="#e9eef5"/><circle cx="{sx+250}" cy="267" r="10" fill="#fff" stroke="#9aa5b1" stroke-width="2"/>'); t(sx+165,275,"SG90",20,"#fff",700,"middle")
# capacitor
y=bot[2]; mx=(cx(3)+cx(8))/2
wire(f'M{cx(3)} {y} H{mx-30}',"#8a939e",4); wire(f'M{mx+30} {y} H{cx(8)}',"#8a939e",4)
a(f'<rect x="{mx-46}" y="{y-34}" width="92" height="68" rx="10" fill="#243b6b"/><rect x="{mx+24}" y="{y-34}" width="22" height="68" rx="6" fill="#d5dbe3"/>'); t(mx+35,y+7,"−",22,"#111",700,"middle"); t(mx-12,y-2,"4700",14,"#fff",700,"middle"); t(mx-12,y+15,"µF",14,"#fff",700,"middle")
# lamp
wire(f'M{hx(4)} {py+56} V{py+132} H800 V548 H{cx(20)} V{bot[4]}',G); wire(f'M{hx(5)} {py+56} V{py+118} H782 V574 H{cx(16)} V{bot[4]}',P)
for i,n,c in((4,"9",G),(5,"11",P)):
    a(f'<circle cx="{hx(i)}" cy="{py+56}" r="11" fill="none" stroke="{c}" stroke-width="4"/><circle cx="{hx(i)}" cy="{py+92}" r="13" fill="{c}" stroke="#fff" stroke-width="1.5"/>'); t(hx(i),py+97,n,14,"#fff",700,"middle")
t(hx(8)+22,py+97,"inner row: 1, 3, 5 … 17",15,"#fff")
y=bot[2]; wire(f'M{cx(16)} {y} H{cx(18)}',"#8a939e",4)
a(f'<rect x="{cx(17)-21}" y="{y-9}" width="42" height="18" rx="6" fill="#e6cfa0" stroke="#a58a55"/>')
for k,c in enumerate((R,R,"#6b3e1d","#c9a227")): a(f'<rect x="{cx(17)-15+k*8}" y="{y-9}" width="5" height="18" fill="{c}"/>')
a(f'<rect x="{cx(17)-24}" y="{y+13}" width="48" height="19" rx="4" fill="#fafafa"/>'); t(cx(17),y+27,"220 Ω",13,w=700,an="middle")
wire(f'M{cx(18)} 330 V{bot[0]}',"#8a939e",4); wire(f'M{cx(20)} 330 V{bot[0]}',"#8a939e",4)
a(f'<rect x="{cx(18)-30}" y="208" width="120" height="126" rx="8" fill="#fffbe6" stroke="#d4a900" stroke-width="3"/>'); t(cx(19),262,"LED",18,w=700,an="middle"); t(cx(19),284,"panel",18,w=700,an="middle")
t(cx(18)-2,324,"long +",12,P,700,"middle"); t(cx(20)+3,324,"short −",12,G,700,"middle")

# relay control wires (white drawn with a dark edge)
RR,BK="#ff5a5f","#111"
ry=1040
def white(p): a(f'<path d="{p}" fill="none" stroke="#39424e" stroke-width="10" stroke-linejoin="round" stroke-linecap="round"/><path d="{p}" fill="none" stroke="#fff" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"/>')
white(f'M{hx(6)} {py+56} V{py+205} H325 V{ry}')
wire(f'M{hx(8)} {py+56} V{py+205} H385 V{ry}',RR)
wire(f'M{hx(9)} {py+28} V640 H820 V990 H445 V{ry}',BK)
for i,n,c,f in((6,"13","#fff","#1c2430"),(8,"17",RR,"#fff")):
    a(f'<circle cx="{hx(i)}" cy="{py+56}" r="11" fill="none" stroke="{c}" stroke-width="4"/><circle cx="{hx(i)}" cy="{py+92}" r="13" fill="{c}" stroke="#39424e" stroke-width="1.5"/>'); t(hx(i),py+97,n,14,f,700,"middle")
a(f'<circle cx="{hx(9)}" cy="{py+28}" r="11" fill="none" stroke="#fff" stroke-width="4"/><circle cx="{hx(9)}" cy="{py-18}" r="15" fill="{BK}"/>'); t(hx(9),py-12,"20",16,"#fff",700,"middle")
# relay board
a(f'<rect x="270" y="{ry}" width="230" height="150" rx="10" fill="#22262b"/>')
for x,n in((325,"signal"),(385,"V+"),(445,"GND")): a(f'<rect x="{x-9}" y="{ry-6}" width="18" height="16" rx="3" fill="#e9eef5" stroke="#39424e"/>'); t(x,ry+28,n,14,"#fff",700,"middle")
t(385,ry+76,"Relay",22,"#fff",700,"middle")
for x,n in((315,"COM"),(385,"NC"),(455,"NO")): t(x,ry+118,n,16,"#fff",700,"middle"); a(f'<rect x="{x-13}" y="{ry+128}" width="26" height="24" rx="3" fill="#2f6fd0"/>')
t(455,ry+172,"empty",14,"#4a5568",an="middle")
# extender
ey=1270
a(f'<rect x="150" y="{ey-10}" width="470" height="110" rx="12" fill="#f3f5f7" stroke="#9aa5b1" stroke-width="2"/>')
for k,c in enumerate(("#111","#fff","#2e9e4f")):
    y=ey+36+k*20
    (white if c=="#fff" else lambda p: wire(p,c))(f'M150 {y} H620')
wire(f'M150 {ey+12} H315 V{ry+146}',R); wire(f'M620 {ey+12} H385 V{ry+146}',R)
for x,l1,l2 in((60,"plug","end"),(620,"socket","end")): a(f'<rect x="{x}" y="{ey-14}" width="90" height="118" rx="8" fill="#39424e"/>'); t(x+45,ey+42,l1,16,"#fff",700,"middle"); t(x+45,ey+62,l2,16,"#fff",700,"middle")
t(385,ey+128,"Your USB extender: only red is cut. Black, white and green stay whole.",16,an="middle")
t(730,ey+22,"Red from the plug end goes in COM.",15); t(730,ey+46,"Red from the socket end goes in NC.",15); t(730,ey+70,"This white is a data wire in the cable, not the relay's white.",15,"#4a5568")
# legend
lx=850; t(lx,420,"What goes where",20,w=700)
for k,(c,h,l) in enumerate(((R,"Red: 5 V","Pi pin 2, servo red, capacitor long leg"),(K,"Brown or black: ground","Pi pin 6, servo brown, capacitor striped side"),(S,"Orange: signal","Pi pin 12, servo orange"),(P,"Purple: lamp on and off","Pi pin 11, 220 Ω resistor, LED long leg"),(G,"Gray: lamp ground","Pi pin 9, LED short leg"),("#fff","New, white: relay on and off","Pi pin 13, relay signal"),("#ff5a5f","New, red: relay power, 3.3 V","Pi pin 17, relay V+"),("#111","New, black: relay ground","Pi pin 20, relay GND"))):
    y=452+k*56; a(f'<rect x="{lx}" y="{y-14}" width="26" height="44" rx="6" fill="{c}" stroke="#4a5568" stroke-width="{2 if c=="#fff" else 0}"/>'); t(lx+40,y+2,h,17,w=700); t(lx+40,y+24,l,15,"#4a5568")
a(f'<rect x="{lx}" y="920" width="380" height="164" rx="12" fill="#fff4e0" stroke="{S}" stroke-width="2"/>'); t(lx+18,951,"Check before you power on",18,w=700)
for k,q in enumerate(("Relay red is on 17, never on 2 or 4 (5 V).","White is on 13, right beside purple on 11.","Match the names on the relay, not positions.","Nothing is in NO. Bare copper is taped.")): t(lx+18,979+k*26,q,15)
open(D+"/w.html","w").write('<meta charset=utf-8><body style="margin:0;background:#fff"><svg xmlns="http://www.w3.org/2000/svg" width="1270" height="1430" font-family="Inter,DejaVu Sans,Arial,sans-serif">'+"".join(o)+"</svg>")
