"""Sleep timer and lock-screen info of the radio page, in real Chrome with a faked clock. Usage: sleep_timer.py [URL]"""
import sys, tempfile
from playwright.sync_api import sync_playwright
U = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page/'
bad = 0
def ok(c, m):
    global bad; print(('PASS ' if c else 'FAIL ') + m); bad += not c
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', args=['--autoplay-policy=no-user-gesture-required', '--mute-audio'])
    for name, vp in (('phone', {'width': 390, 'height': 844}), ('desktop', {'width': 1280, 'height': 900})):
        pg = b.new_page(viewport=vp); err = []; pg.on('pageerror', lambda e: err.append(str(e)))
        pg.clock.install(); pg.goto(U, wait_until='domcontentloaded'); pg.wait_for_timeout(1500)
        lab = lambda: pg.inner_text('#naplab').strip().lower()
        ok(lab() == 'off', name + ' timer starts off')
        w = pg.evaluate("[document.documentElement.scrollWidth, innerWidth]"); ok(w[0] <= w[1], f'{name} no sideways scroll {w}')
        pg.locator('.controls').screenshot(path=f'{tempfile.gettempdir()}/controls-{name}.png')
        if name == 'phone':
            pg.click('#play'); pg.wait_for_timeout(3000)
            ok(pg.evaluate("!document.getElementById('audio').paused"), 'plays')
            pg.click('#nap'); ok(lab() == '30 min', 'one press: ' + lab())
            pg.click('#nap'); pg.click('#nap'); ok(lab() == '90 min', 'three presses: ' + lab())
            pg.click('#nap'); ok(lab() == 'off', 'four presses: off')
            pg.click('#nap'); v0 = pg.evaluate("document.getElementById('audio').volume")
            pg.clock.fast_forward(29 * 60000 + 30000); pg.wait_for_timeout(1500)
            v1 = pg.evaluate("document.getElementById('audio').volume"); ok(0 < v1 < 0.6 * v0, f'fading: {v0:.2f} -> {v1:.2f}')
            ok(pg.evaluate("localStorage.lwVol") == '0.8', 'the fade is not saved as the volume')
            m = pg.evaluate("navigator.mediaSession.metadata&&[navigator.mediaSession.metadata.title,navigator.mediaSession.metadata.artist,navigator.mediaSession.metadata.artwork.length]"); ok(bool(m and m[0]), f'lock screen: {m}')
            pg.clock.fast_forward(40000); pg.wait_for_timeout(1500)
            ok(pg.evaluate("document.getElementById('audio').paused"), 'stopped after 30 min'); ok(lab() == 'off', 'timer reset')
            ok(abs(pg.evaluate("document.getElementById('audio').volume") - v0) < .01, 'volume restored for the next play')
        ok(not err, f'{name} no page errors {err[:2]}'); pg.close()
    b.close()
sys.exit(bad)
