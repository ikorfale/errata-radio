"""stills of the night at given minutes: still.py OUT.png MIN..."""
import sys,os; sys.path.insert(0,'tv2'); import scene2 as s
from PIL import Image
class N: notes=[]; now={}
s.caption=lambda *k: Image.new("RGBA",(s.W,190))
t0=1798309200; ims=[]
for m in map(int,sys.argv[2:]):
    sc=s.Scene(N()); N.now={"daypart":"night" if ((t0+m*60)//10800)%4==1 else "deep-night","bpm":50,"brightness":.2,"movement":"x","key":"y"}
    for n in range(3): px=sc.render(t0+m*60+n/15)
    k=1-.72*s.smooth(900,2700,m*60); ims.append(Image.frombytes("RGB",(s.W,s.H),px.translate(bytes(int(i*k+.5) for i in range(256)))).resize((640,360)))
o=Image.new("RGB",(1280,360*((len(ims)+1)//2)))
for i,im in enumerate(ims): o.paste(im,(640*(i%2),360*(i//2)))
o.save(sys.argv[1])
