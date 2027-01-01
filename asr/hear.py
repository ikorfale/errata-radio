"""hear.py MODEL THREADS: transcribe wav/*.wav as they appear (150 files), one JSON line each, resumable."""
import sys,os,glob,json,time
from faster_whisper import WhisperModel
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
def load(f):
    sr,x=wavfile.read(f); return resample_poly(x/32768,16000,sr).astype(np.float32)   # PyAV 19 broke faster-whisper's own decoder
m,t=sys.argv[1],int(sys.argv[2]); o=f'heard-{m}.jsonl'
done={json.loads(l)['f'] for l in open(o)} if os.path.exists(o) else set()
M=WhisperModel(m,device='cpu',compute_type='int8',cpu_threads=t,local_files_only=True); out=open(o,'a'); idle=0
while len(done)<150 and idle<60:
    new=[f for f in sorted(glob.glob('wav/*.wav')) if f not in done and time.time()-os.path.getmtime(f)>2]
    if not new: time.sleep(2); idle+=1; continue
    idle=0; f=new[0]; s=time.time()
    seg,_=M.transcribe(load(f),language='en',beam_size=5,temperature=0,max_new_tokens=40,condition_on_previous_text=False)
    seg=list(seg); done.add(f)
    out.write(json.dumps(dict(f=f,text=' '.join(x.text.strip() for x in seg),s=round(time.time()-s,1),lp=[round(x.avg_logprob,2) for x in seg],ns=[round(x.no_speech_prob,2) for x in seg]))+'\n'); out.flush()
