"""Cut the signal loops for /signals from the finished films (no narrator in any of them).
Each loop: the stretch [a,b] of the film's sound, mono, seam crossfaded, then `gap` s of near silence."""
import hashlib, json, subprocess, numpy as np, sys, os
SR = 44100; OUT = os.path.dirname(os.path.abspath(__file__))+'/site/signals/'; M = os.environ.get('FILMS', os.path.dirname(os.path.abspath(__file__))+'/../../media')+'/'
CUT = {'mars-wind': ('wind-on-mars', 14.0, 21.8, 2.2), 'mars-hum': ('mars-hum', 13.5, 29.9, 0), 'moon-knock': ('knocking-moon', 0, 28, 0),
       '44-minutes': ('44-minutes', 0, 29.4, 0), 'dust-planet': ('melting-planet', 0, 30.06, 0)}
def main():
    env = {}
    for name, (film, a, b, gap) in CUT.items():
        raw = subprocess.run(['ffmpeg','-v','error','-i',M+film+'.mp4','-ac','1','-ar',str(SR),'-f','f32le','-'], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, 'f4')[int(a*SR):int(b*SR)].astype('f8'); n = int(.25*SR); r = np.linspace(0, np.pi/2, n)
        if gap: x[:n] *= np.sin(r); x[-n:] *= np.cos(r); x = np.r_[x, np.zeros(int(gap*SR))]
        else: x[:n] = x[:n]*np.sin(r)+x[-n:]*np.cos(r); x = x[:-n]
        p = abs(x).max(); x *= min(1, .85/p)
        subprocess.run(['ffmpeg','-v','error','-y','-f','f32le','-ar',str(SR),'-ac','1','-i','-','-c:a','libmp3lame','-b:a','112k','-map_metadata','-1',OUT+name+'.mp3'], input=x.astype('f4').tobytes(), check=True)
        k = SR//20; e = np.sqrt((x[:len(x)//k*k].reshape(-1, k)**2).mean(1)); e = np.clip(e/np.percentile(e, 98), 0, 1)**.7          # 20 values a second for the picture
        env[name] = {'dur': round(len(x)/SR, 4), 'v': hashlib.md5(open(OUT+name+'.mp3', 'rb').read()).hexdigest()[:8], 'env': ''.join('0123456789abcdef'[int(round(q*15))] for q in e)}
        print(name, round(len(x)/SR, 3), 's  rms dB', round(20*np.log10(np.sqrt((x**2).mean())), 1), ' peak', round(abs(x).max(), 2), ' seam step', round(abs(x[0]-x[-1]), 4), os.path.getsize(OUT+name+'.mp3')//1024, 'KB')
    json.dump(env, open(OUT+'envelopes.json', 'w'))
main()
