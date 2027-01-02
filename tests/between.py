"""The /between dial in a real browser: every station must be heard, static must fade, live streams must close.
usage: between.py [URL] [SHOTDIR] [phone|desk]   (run the two parts side by side)"""
import sys, time, math
from playwright.sync_api import sync_playwright
URL = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page/between'; OUT = sys.argv[2] if len(sys.argv) > 2 else None
TAP = """(()=>{const A=window.AudioContext,o=AudioNode.prototype.connect;window.__an=null;
AudioNode.prototype.connect=function(d,...r){if(d instanceof AudioDestinationNode){const a=this.context.createAnalyser();a.fftSize=8192;window.__an=a;o.call(this,a)}return o.call(this,d,...r)}})()"""
RMS = "()=>{const b=new Float32Array(8192);window.__an.getFloatTimeDomainData(b);return Math.sqrt(b.reduce((s,x)=>s+x*x,0)/8192)}"
bad = []
def check(ok, what): print('PASS' if ok else 'FAIL', what); ok or bad.append(what)
with sync_playwright() as p:
    kw = dict(args=['--autoplay-policy=no-user-gesture-required'])
    try: b = p.chromium.launch(**kw)
    except Exception: b = p.chromium.launch(executable_path='/usr/bin/chromium', **kw)
    for name, vp in (('phone', {'width': 412, 'height': 860}), ('desk', {'width': 1280, 'height': 900})):
        if len(sys.argv) > 3 and sys.argv[3] != name: continue
        c = b.new_context(viewport=vp, device_scale_factor=2 if name == 'phone' else 1); g = c.new_page(); errs = []
        g.on('pageerror', lambda e: errs.append(str(e))); g.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
        g.add_init_script(TAP); g.goto(URL); time.sleep(1.2)
        if OUT: g.screenshot(path=f'{OUT}/{name}-off.png')
        check(g.evaluate('document.documentElement.scrollWidth<=innerWidth'), name+': no sideways scroll')
        if name == 'desk':
            check('off' in g.inner_text('#card h2'), 'starts off'); g.click('#power'); time.sleep(1); base = g.evaluate(RMS); check(base > .005, f'static audible {base:.3f}')
            for s in g.evaluate('window.__between.S.map(s=>[s.id,s.f,s.name,!!s.live])'):
                g.evaluate(f'window.__between.f={s[1]}'); ok = False
                for _ in range(40):
                    time.sleep(.25); ok = g.inner_text('#card h2') == s[2]
                    if ok: break
                v = [];
                for _ in range(24): v.append(g.evaluate(RMS)); time.sleep(.12)
                check(ok and max(v) > .003, f'{s[0]}: card {ok}, sound {min(v):.4f}..{max(v):.4f}')
                if OUT and s[0] in ('moon-knock', 'longwave'): g.screenshot(path=f'{OUT}/{s[0]}.png')
            check('all 8' in g.inner_text('#count'), 'logbook complete'); g.evaluate('window.__between.f=225'); time.sleep(4)
            check(g.evaluate('window.__between.S.every(s=>!s.el)'), 'live streams closed after leaving'); v = [g.evaluate(RMS) for _ in range(5)]; check(min(v) > .005, 'static is back')
            check(g.inner_text('#card h2') == 'Only static', 'between stations says so')
            fps = g.evaluate("new Promise(r=>{let n=0,t=performance.now();(function f(){n++;performance.now()-t>2000?r(n/2):requestAnimationFrame(f)})()})"); print('fps', fps)
            g.click('#up'); time.sleep(4); check(abs(g.evaluate('window.__between.f')-234) < .05, 'seek up lands on 234')
            g.focus('#set'); g.keyboard.press('ArrowLeft'); time.sleep(.2); check(abs(g.evaluate('window.__between.f')-233.75) < .05, 'arrow key tunes')
            g.reload(); time.sleep(1); check('all 8' in g.inner_text('#count'), 'logbook survives a reload')
        else:
            bx = g.locator('#set').bounding_box(); y = bx['y']+150; f0 = g.evaluate('window.__between.f'); g.mouse.move(300, y); g.mouse.down(); [g.mouse.move(300-i*12, y) for i in range(12)]; time.sleep(.2); g.mouse.up(); time.sleep(.3)
            f1 = g.evaluate('window.__between.f'); check(f1 > f0+5, f'drag left tunes up {f0:.1f}->{f1:.1f}')
            if OUT: g.click('#power'); g.evaluate('window.__between.f=171'); time.sleep(4); g.screenshot(path=f'{OUT}/phone-on.png', full_page=True)
        check(not errs, f'{name}: no errors {errs[:3]}'); c.close()
    b.close()
print('FAILED' if bad else 'ALL PASS', len(bad)); sys.exit(bool(bad))
