import json,subprocess,glob,os,time
from concurrent.futures import ThreadPoolExecutor
os.chdir(os.path.expanduser('~/work/')+'lab/radio/asr'); os.makedirs('mp3',exist_ok=True)
def go(f):
    m='mp3/'+os.path.basename(f)[:-4]+'.mp3'; subprocess.run(['ffmpeg','-loglevel','error','-y','-i',f,m],check=True); s=time.time()
    r=subprocess.run([os.path.expanduser('~/work/')+'tools/oa','hear',m,'--lang','en'],capture_output=True,text=True,timeout=90)
    return dict(f=f,text=' '.join(r.stdout.split()),s=round(time.time()-s,1),rc=r.returncode)
with ThreadPoolExecutor(6) as ex: R=list(ex.map(go,sorted(glob.glob('wav/*.wav'))))
print('failed calls',sum(r['rc']!=0 for r in R))
open('heard-openai-en.jsonl','w').writelines(json.dumps(r)+'\n' for r in R)
