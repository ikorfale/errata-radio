"""The sample button in a real browser: plays, captions follow, stops the live stream and is stopped by it, ends cleanly."""
import sys
from playwright.sync_api import sync_playwright
U=sys.argv[1] if len(sys.argv)>1 else 'https://radio.errata.page/'
ok=True
def chk(n,c):
    global ok; ok&=bool(c); print('ok  ' if c else 'FAIL',n)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--autoplay-policy=no-user-gesture-required'])
    for name,w,h in (('desktop',1280,1500),('phone',390,1500)):
        g=b.new_page(viewport={'width':w,'height':h},user_agent='errata-check/1 headless'); err=[]; g.on('pageerror',lambda e:err.append(str(e)))
        g.add_init_script("const O=window.Audio;window.Audio=function(u){return window.__s=new O(u)}")
        g.goto(U); g.wait_for_timeout(1500)
        g.click('#minute'); g.wait_for_timeout(2500)
        chk(name+' sample plays',g.evaluate('__s.currentTime>1&&!__s.paused')); chk(name+' first caption',"Deep Night" in g.inner_text('#minutecap'))
        g.evaluate('__s.currentTime=30'); g.wait_for_timeout(900); chk(name+' caption follows',"Noon" in g.inner_text('#minutecap'))
        g.screenshot(path=f'out/minute-{name}.png')
        g.click('#play'); g.wait_for_timeout(2500)
        chk(name+' live stops the sample',g.evaluate('__s.paused')); chk(name+' live is on',g.get_attribute('#play','aria-pressed')=='true')
        g.click('#minute'); g.wait_for_timeout(1200); chk(name+' sample stops live',g.get_attribute('#play','aria-pressed')=='false' and g.evaluate('!__s.paused'))
        g.evaluate('__s.currentTime=__s.duration-0.6'); g.wait_for_timeout(1800); chk(name+' end text',"24 December" in g.inner_text('#minutecap')); chk(name+' button restored',"one minute" in g.inner_text('#minute').lower())
        g.click('#minute'); g.wait_for_timeout(700); g.click('#minute'); g.wait_for_timeout(300); chk(name+' second press stops',g.evaluate('__s.paused')); chk(name+' no script errors',not err); print(err)
        chk(name+' no sideways scroll',g.evaluate('document.documentElement.scrollWidth<=innerWidth'))
    b.close()
sys.exit(not ok)
