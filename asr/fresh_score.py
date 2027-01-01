"""fresh_score.py [--openai]: read-out of the second stage (PREREG.md). --openai asks the outside judge once about every try."""
import json,glob,os,random,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
A=os.path.expanduser('~/work/')+'lab/radio/asr/'; sys.path.insert(0,A)
from candidate_worker import wer,MAX_WER
P=[json.loads(l) for f in sorted(glob.glob(A+'fresh-[0-9].jsonl')) for l in open(f)]
T=[dict(t,key=f"{p['hour']}-{p['slot']}-{k}",first=k==0) for p in P for k,t in enumerate(p['asr']['tries'])]
allines=sorted({t['line'] for t in T}|{x['text'] for x in json.load(open(A+'lines.json'))})
fp=n=0
for t in T:
    for d in random.Random(t['key']).sample([l for l in allines if l!=t['line']],20): fp+=wer(d,t['heard'] or '')<=MAX_WER; n+=1
k=[sum(p['words'] and len(p['asr']['tries'])==j for p in P) for j in (1,2,3)]
print(f"phrases {len(P)}; keep words {sum(k)} = {sum(k)/len(P):.0%} (1st line {k[0]}, 2nd {k[1]}, 3rd {k[2]}); recordings {len(T)}, passed {sum(t['wer']<=MAX_WER for t in T)}; wrong-line passes {fp}/{n} = {fp/n:.2%}; recogniser failures {sum(t['heard'] is None for t in T)}")
o=A+'fresh-openai.json'; J=json.load(open(o)) if os.path.exists(o) else {}
if '--openai' in sys.argv:
    def go(t):
        m=A+'mp3/'+t['key']+'.mp3'; subprocess.run(['ffmpeg','-loglevel','error','-y','-i',A+'fresh/'+t['key']+'.wav',m],check=True)
        r=subprocess.run([os.path.expanduser('~/work/')+'tools/oa','hear',m,'--lang','en'],capture_output=True,text=True,timeout=90); return t['key'],' '.join(r.stdout.split()) if r.returncode==0 else None
    with ThreadPoolExecutor(6) as ex: J.update(ex.map(go,[t for t in T if J.get(t['key']) is None]))
    json.dump(J,open(o,'w'),indent=0)
if J:
    g=lambda s:(sum(wer(t['line'],J[t['key']])<=.5 for t in s),len(s))
    S=[t for t in T if J.get(t['key']) is not None]; acc=[t for t in S if t['wer']<=MAX_WER]; rej=[t for t in S if t['wer']>MAX_WER]; first=[t for t in S if t['first']]
    for nm,s in (('accepted here',acc),('refused here',rej),('all lines as written',first)): a,b=g(s); print(f"OpenAI hears (WER<=0.5): {nm:22s} {a}/{b} = {a/max(b,1):.0%}")
if '-v' in sys.argv:
    for t in T: print(t['wer'],t['line'],'|',t['heard'],'|',J.get(t['key']))
