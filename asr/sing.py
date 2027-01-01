import json,glob,os,random,sys,tempfile
sys.path.insert(0,os.path.expanduser('~/work/')+'lab/radio')
import numpy as np
from scipy.io import wavfile
from concurrent.futures import ThreadPoolExecutor
import voice_worker as vw
D=os.path.expanduser('~/work/')+'lab/radio/asr/'
P=[]
for f in sorted(glob.glob(os.path.expanduser('~/work/')+'lab/radio/data/voice_cache/*/*.json')):
    p=json.load(open(f)); a=p.get('asr')
    if a and a['heard'] is not None: P.append(p)
random.Random(1).shuffle(P); P=P[:120]
def go(i):
    p=P[i]; text=p.get('sung_as_written') or p['lyrics']; beats=vw.held(p['beats'],p['bpm']); jobs=[('w',text)]
    if i<30: jobs.append(('v',' '.join([['ah','oh','ooh','ay','ee','oo'][i%6]]*len(p['midi']))+'.'))
    for k,t in jobs:
        o=f'{D}wav/{i:03d}{k}.wav'
        if os.path.exists(o): continue
        with tempfile.TemporaryDirectory() as tmp: x=vw.sing(p['body'],p['midi'],beats,t,p['bpm'],tmp)
        wavfile.write(o,vw.SR,(x/(np.abs(x).max()+1e-9)*.9*32767).astype(np.int16))
    return dict(i=i,text=text,body=p['body'],hour=p['hour'],slot=p['slot'],heard=p['asr']['heard'],wer=p['asr']['wer'],harmony=bool(p['harmony']))
with ThreadPoolExecutor(4) as ex: R=list(ex.map(go,range(len(P))))
json.dump(R,open(D+'lines.json','w'),indent=0); print(len(R),'done')
