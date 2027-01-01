import json,glob,re,collections,sys
import numpy as np
P=[]
for f in glob.glob('data/voice_cache/*/*.json'):
    p=json.load(open(f)); a=p.get('asr')
    if a and a['heard'] is not None: p['text']=p.get('sung_as_written') or p['lyrics']; p['ok']=a['wer']<=.5; P.append(p)
print(len(P),'lines, pass',sum(p['ok'] for p in P))
def tab(name,key,least=5):
    d=collections.defaultdict(list)
    for p in P: d[key(p)].append(p['ok'])
    print('\n'+name); 
    for k,v in sorted(d.items(),key=lambda x:-np.mean(x[1])):
        if len(v)>=least: print(f'  {str(k):28s} {sum(v):3d}/{len(v):3d} {np.mean(v):.0%}')
w=lambda p:re.findall(r'[a-z]+',p['text'].lower())
tab('opening two words',lambda p:' '.join(w(p)[:2]),4)
tab('body',lambda p:p['body']); tab('bpm',lambda p:int(p['bpm']//10*10)); tab('words',lambda p:len(w(p)))
tab('syllables',lambda p:len(p['midi'])); tab('mean pitch',lambda p:int(np.mean(p['midi'])//4*4))
tab('sec per syllable',lambda p:round(sum(p['beats'])*60/p['bpm']/len(p['midi'])*2)/2)
print(collections.Counter(p['text'] for p in P).most_common(6)); print({k:v for k,v in P[0].items() if k!='midi'})
