"""ears.py: ten fresh lines for a human listener, shuffled: 4 only Parakeet followed, 4 only OpenAI followed, 2 neither. Key goes to ears-key.json."""
import json,glob,os,random,sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
A=os.path.dirname(os.path.abspath(__file__))+'/'; sys.path.insert(0,A)
from candidate_worker import wer
J=json.load(open(A+'fresh-openai.json')); G={'parakeet':[],'openai':[],'neither':[]}
for f in sorted(glob.glob(A+'fresh-[0-9].jsonl')):
    for p in map(json.loads,open(f)):
        for k,t in enumerate(p['asr']['tries']):
            key=f"{p['hour']}-{p['slot']}-{k}"; a=t['wer']<=.34; o=wer(t['line'],J[key])<=.34; x=t['wer']>.5; y=wer(t['line'],J[key])>.5
            g='parakeet' if a and y else 'openai' if o and x else 'neither' if x and y else None
            if g: G[g].append((key,t['line'],t['heard'],J[key]))
r=random.Random(37); S=[(g,)+x for g,n in (('parakeet',4),('openai',4),('neither',2)) for x in r.sample(G[g],n)]; r.shuffle(S)
print({g:len(v) for g,v in G.items()}); out=[]; SR=44100; gap=np.zeros(int(.7*SR))
for i,s in enumerate(S,1):
    sr,n=wavfile.read(f'{A}ears/n{i}.wav'); n=resample_poly(n/32768,SR,sr); sr,x=wavfile.read(f'{A}fresh/{s[1]}.wav'); x=x/32768
    if sr!=SR: x=resample_poly(x,SR,sr)
    nz=np.nonzero(np.abs(x)>.01)[0]; x=x[max(0,nz[0]-2000):nz[-1]+8000]; x*=.1/np.sqrt((x**2).mean()); x*=min(1,.95/np.abs(x).max())
    out+=[n*.5/np.abs(n).max(),gap,x,gap,x,gap,gap]
o=np.concatenate(out); wavfile.write(A+'ears/ears.wav',SR,(o*32767).astype(np.int16)); json.dump(S,open(A+'ears-key.json','w'),indent=0,ensure_ascii=False); print(round(len(o)/SR),'s')
