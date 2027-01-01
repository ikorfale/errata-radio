"""fresh.py K N: second stage of PREREG.md. Shard K of N of 60 unseen worded phrases through the new worker code; every try's audio is kept."""
import json,glob,os,random,sys,tempfile,shutil
sys.path.insert(0,os.path.expanduser('~/work/')+'lab/radio')
sys.path.insert(0,os.path.expanduser('~/work/')+"lab/radio/asr"); import voice, candidate_worker as vw
K,N=int(sys.argv[1]),int(sys.argv[2]); A=os.path.expanduser('~/work/')+'lab/radio/asr/'; os.makedirs(A+'fresh',exist_ok=True)
seen={(x['hour'],x['slot']) for x in json.load(open(A+'lines.json'))}; P=[]
for f in sorted(glob.glob(A+'../data/voice_cache/*/*.json')):
    q=json.load(open(f)); a=q.get('asr')
    if a and a['heard'] is not None and (q['hour'],q['slot']) not in seen and q['hour']<=499672: P.append((q['hour'],q['slot']))
random.Random(2).shuffle(P); P=P[:60]
n=0; old=vw.heard
def keep(x,tmp):
    global n
    h=old(x,tmp); shutil.copy(tmp+'/asr.wav',f'{A}fresh/{cur[0]}-{cur[1]}-{n}.wav'); n+=1; return h
vw.heard=keep
with open(f'{A}fresh-{K}.jsonl','w') as o:
    for cur in P[K::N]:
        n=0; p=voice.plan(*cur,vw.nsyl)
        with tempfile.TemporaryDirectory() as tmp: vw.sing_words(p,vw.held(p['beats'],p['bpm']),tmp)
        o.write(json.dumps(p)+'\n'); o.flush()
vw.EAR.close()
