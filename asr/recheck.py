import json,subprocess,os
from concurrent.futures import ThreadPoolExecutor
L=json.load(open('lines.json')); os.makedirs('mp3',exist_ok=True)
def go(i):
    m=f'mp3/{i:03d}.mp3'; subprocess.run(['ffmpeg','-loglevel','error','-y','-i',f'wav/{i:03d}w.wav',m],check=True)
    r=subprocess.run([os.path.expanduser('~/work/')+'tools/oa','hear',m],capture_output=True,text=True,timeout=90); return i,(r.stdout.strip().splitlines() or [''])[-1],r.returncode
with ThreadPoolExecutor(4) as ex: R=list(ex.map(go,range(20)))
json.dump(R,open('openai-again.json','w'))
import sys; sys.path.insert(0,'..')
from voice_worker import wer
same=sum((wer(L[i]['text'],h)<=.5)==(L[i]['wer']<=.5) for i,h,_ in R); print('same verdict',same,'/',len(R),'same text',sum(h==L[i]['heard'] for i,h,_ in R),'rc',{c for *_,c in R})
for i,h,_ in R: print(i,L[i]['text'],'| log:',L[i]['heard'],'| again:',h)
