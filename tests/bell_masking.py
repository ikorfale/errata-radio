"""Is bell k audible? Bell alone vs bed in ERB-wide bands, 46 ms frames, first 4 s after the strike.
A tone is heard roughly when it is above bed-4 dB in its band. Prints the share of frames where the bell stands out,
the extra dB needed for 75%, peaks, and a -30 dB control that must read 0%. usage: bell_masking.py INDEX (0..36)"""
import os,sys,numpy as np
from scipy.signal import resample_poly
sys.path[0]=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')
import midnights as M,synth
k=int(sys.argv[1]); SR=synth.SR; at,i,y=M.STRIKES[k]; t0=at-12
skip=[(h,s) for h in {int(t0//3600),int((at+20)//3600)} for s in synth.voice.phrase_slots(h)]
o={}
for b in (1,0):
    r=synth.Radio(t0,skip_voice=skip); L=[]
    while r.t<at+8:
        if b: M.mix(r,2.0)
        L.append(r.render(2.0))
    o[b]=np.concatenate(L,axis=1)
bell=(o[1]-o[0]).mean(0); bed=o[0].mean(0); N=8192; H=2048
fr=np.fft.rfftfreq(N,1/SR); w=np.hanning(N)
c=[150.]
while c[-1]<6000: c.append(c[-1]+24.7*(4.37*c[-1]/1000+1))
def S(x,a): 
    p=abs(np.fft.rfft(x[a:a+N]*w))**2
    return np.array([p[(fr>=lo)&(fr<hi)].sum()+1e-12 for lo,hi in zip(c,c[1:])])
fs=range(12*SR,16*SR,H)
B=np.array([S(bell,a) for a in fs]); D=np.array([S(bed,a) for a in fs])
R=10*np.log10(B/D)
pk=lambda g: 20*np.log10(abs(resample_poly(o[0]+(o[1]-o[0])*10**(g/20),4,1,axis=1)).max())
aud=lambda g: 100*((R+g>-4).any(1)).mean()
need=next((g for g in range(0,10) if aud(g)>=75),10)
print(k,M.pitch(at,i),"now %.0f%% need +%d -> %.0f%% peak %.1f now %.1f control-30 %.0f%%"%(aud(0),need,aud(need),pk(need),pk(0),aud(-30)),flush=True)
assert aud(-30)==0 and pk(0)<-1 and (k<2 or aud(0)>=60),'bell masked, or the instrument is broken'
