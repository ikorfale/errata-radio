"""score.py: local recognisers against OpenAI's logged verdicts on the same sung lines. See PREREG.md."""
import json,glob,os,re,random,sys
sys.path.insert(0,'..')
from voice_worker import wer
L=json.load(open('lines.json')); T=[x['text'] for x in L]
def decoys(heard):
    """every recording against 20 wrong lines; seed fixed so all models meet the same decoys"""
    fp=n=top=0
    for i,h in heard.items():
        d=random.Random(i).sample([t for t in T if t!=T[i]],20); w=[wer(t,h) for t in d]
        fp+=sum(x<=.5 for x in w); n+=20; top+=wer(T[i],h)<min(w)
    return fp,n,top
def row(name,heard,voc=None,sec=None):
    ok={i:wer(T[i],h)<=.5 for i,h in heard.items()}; fp,n,top=decoys(heard)
    ag=sum(ok[i]==(L[i]['wer']<=.5) for i in ok); m=len(ok)
    both=sum(ok[i] and L[i]['wer']<=.5 for i in ok); o=sum(L[i]['wer']<=.5 for i in ok)
    print(f"{name:16s} n={m} pass={sum(ok.values())} (OpenAI passes {o}, both {both}) agree={ag}/{m}={ag/m:.0%} false-pass={fp}/{n}={fp/n:.2%} true-line-closest={top}/{m}"+
          (f" vocalise-pass={sum(wer(T[i],h)<=.5 for i,h in voc.items())}/{len(voc)}" if voc else '')+(f" sec/line median={sorted(sec)[len(sec)//2]} max={max(sec)}" if sec else ''))
    return ok
row('OpenAI (log)',{i:x['heard'] for i,x in enumerate(L)})
V={}
for f in sorted(glob.glob('heard-*.jsonl')):
    R=[json.loads(l) for l in open(f)]
    if not R: continue
    k=lambda r:int(r['f'][4:7]); w={k(r):r['text'] for r in R if r['f'][7]=='w'}; v={k(r):r['text'] for r in R if r['f'][7]=='v'}
    V[f]=(w,row(f[6:-6],w,v,[r['s'] for r in R]))
if '-v' in sys.argv:
    for i,x in enumerate(L):
        print(i,repr(x['text']),'| OA',x['wer'],repr(x['heard']),*[f"| {f[6:-6]} {wer(x['text'],w[i]):.2f} {w[i]!r}" for f,(w,_) in V.items() if i in w])
