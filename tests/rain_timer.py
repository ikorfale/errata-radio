"""Rain page: long timers, remembered timer and volume, fade, in real Chrome with a faked clock. Usage: rain_timer.py [URL]"""
import sys, tempfile
from playwright.sync_api import sync_playwright
U = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page/rain'
bad = 0
def ok(c, m):
    global bad; print(('PASS ' if c else 'FAIL ') + m); bad += not c
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', args=['--autoplay-policy=no-user-gesture-required', '--mute-audio'])
    cx = b.new_context(viewport={'width': 390, 'height': 844}); pg = cx.new_page(); err = []; pg.on('pageerror', lambda e: err.append(str(e)))
    pg.clock.install(); pg.goto(U, wait_until='domcontentloaded'); pg.wait_for_timeout(800)
    lab = lambda: pg.inner_text('#nap').split(': ')[1]; paused = lambda: pg.evaluate("document.getElementById('a').paused")
    w = pg.evaluate("[document.documentElement.scrollWidth, innerWidth]"); ok(w[0] <= w[1], f'no sideways scroll {w}')
    seen = []
    for _ in range(6): pg.click('#nap'); seen.append(lab())
    ok(seen == ['30 min', '60 min', '90 min', '3 h', '8 h', 'off'], f'steps {seen}')
    pg.click('#play'); pg.wait_for_timeout(2500); ok(not paused(), 'plays'); ok(lab() == 'off', 'off stays off on play')
    for _ in range(4): pg.click('#nap')
    ok(lab() == '3 h', 'three hours while playing'); pg.fill('#vol', '0.5'); pg.screenshot(path=tempfile.gettempdir() + '/rain-phone.png')
    pg.clock.fast_forward(61 * 60000); pg.wait_for_timeout(1300); ok(lab() == '1 h 59 min', 'after 61 min: ' + lab())
    pg.clock.fast_forward(118 * 60000 + 20000); pg.wait_for_timeout(1300); v = pg.evaluate("document.getElementById('a').volume"); ok(0 < v < .5, f'fading {v:.2f}')
    pg.clock.fast_forward(60000); pg.wait_for_timeout(1300); ok(paused() and lab() == 'off', 'stopped by the timer')
    pg.reload(wait_until='domcontentloaded'); pg.wait_for_timeout(600); ok(lab() == 'off' and pg.input_value('#vol') == '0.5', 'next visit: volume kept, nothing running')
    pg.click('#play'); pg.wait_for_timeout(1500); ok(lab() == '3 h' and not paused(), 'next play starts the 3 h timer: ' + lab())
    pg.click('#nap'); pg.click('#nap'); ok(lab() == 'off', 'can be turned off'); pg.click('#play'); pg.click('#play'); pg.wait_for_timeout(800); ok(lab() == 'off', 'and off is remembered')
    ok(not err, f'no page errors {err[:2]}'); b.close()
sys.exit(bad)
