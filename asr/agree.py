"""agree.py: do the two recognisers understand the same recordings more often than chance?"""
import json,sys,glob,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')); os.chdir(os.path.dirname(os.path.abspath(__file__)))
from voice_worker import wer
from math import comb
L=json.load(open('lines.json')); rd=lambda f:{r['f'][4:8]:r['text'] for r in map(json.loads,open(f))}
pk,oa=rd('heard-parakeet-v2.jsonl'),rd('heard-openai-en.jsonl'); A=[(x['text'],pk[f"{i:03d}w"],oa[f"{i:03d}w"]) for i,x in enumerate(L)]
J=json.load(open('fresh-openai.json')); B=[(t['line'],t['heard'],J[f"{p['hour']}-{p['slot']}-{k}"]) for f in glob.glob('fresh-[0-9].jsonl') for p in map(json.loads,open(f)) for k,t in enumerate(p['asr']['tries'])]
def fisher(a,b,c,d):
    n=a+b+c+d; r=a+b; k=a+c; return sum(comb(k,x)*comb(n-k,r-x) for x in range(a,min(r,k)+1))/comb(n,r)
for nm,S in (('first 120',A),(f'fresh {len(B)}',B),('all',A+B)):
    for th in (.5,.34):
        a=sum(wer(t,p)<=th and wer(t,o)<=th for t,p,o in S); P=sum(wer(t,p)<=th for t,p,o in S); O=sum(wer(t,o)<=th for t,p,o in S); n=len(S)
        print(f"{nm:10s} WER<={th}: local {P}, OpenAI {O}, both {a} (by chance {P*O/n:.1f}), neither {n-P-O+a} of {n}; one-sided Fisher p={fisher(a,P-a,O-a,n-P-O+a):.3g}")
