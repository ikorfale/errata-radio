"""The New Year bells list on the front page, in a real browser with a shifted clock and different time zones.
Every time on the page must equal midnights.STRIKES. usage: bells_ui.py [URL]"""
import datetime as D, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from playwright.sync_api import sync_playwright
import midnights as M
U = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page/'
want = [D.datetime.fromtimestamp(t, D.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z') for t, *_ in M.STRIKES]; ok = True
def chk(n, c):
    global ok; ok &= bool(c); print('ok  ' if c else 'FAIL', n)
CASES = [  # zone, clock, expected in "yours", expected next, visible, width
    ('Europe/Moscow', '2026-12-27T01:00:00Z', 'Yours rings at your midnight, together with Nairobi, Istanbul and Moscow', '31 Dec, 13:00', True, 1280),
    ('Asia/Kathmandu', '2026-12-31T19:00:00Z', 'Yours rang at your midnight, together with Kathmandu', '1 Jan, 01:15', True, 390),
    ('America/New_York', '2027-01-01T10:30:00Z', 'Yours rang', '1 Jan, 06:00', True, 390),
    ('America/New_York', '2027-01-01T11:01:00Z', 'Yours rang', 'The last bell has rung', True, 390),
    ('Europe/London', '2027-01-01T11:04:00Z', '', '', False, 390)]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path='/usr/bin/google-chrome')
    for z, now, you, nxt, vis, w in CASES:
        c = b.new_context(timezone_id=z, viewport={'width': w, 'height': 1000}, user_agent='errata-check/1 headless'); g = c.new_page(); err = []
        g.on('pageerror', lambda e: err.append(str(e))); g.clock.install(time=now); g.goto(U, wait_until='domcontentloaded'); g.wait_for_timeout(700)
        n = f'{z} {now}'; chk(n + ' visible=' + str(vis), g.is_visible('#nybells') == vis)
        if vis:
            chk(n + ' yours', you in g.inner_text('#nyyou')); chk(n + ' next: ' + g.text_content('#nynext'), nxt in g.text_content('#nynext'))
            chk(n + ' times', g.eval_on_selector_all('#nylist time', 'e=>e.map(x=>x.dateTime)') == want)
            off = {'Europe/Moscow': 180, 'Asia/Kathmandu': 345, 'America/New_York': -300}[z]; rung = 'rang' in you   # 29.12: calendar link, only before the bell
            chk(n + ' calendar link', g.is_visible('#nyics') == (not rung) and (rung or g.get_attribute('#nyics', 'href') == f'/bells/{off}.ics'))
            r = c.request.get(U.rstrip('/') + f'/bells/{off}.ics'); chk(n + ' calendar file', r.status == 200 and r.headers['content-type'].startswith('text/calendar') and 'DTSTART:' + want[[x[0] for x in M.ZONES].index(off)][:19].replace('-', '').replace(':', '') + 'Z' in r.text())
            g.click('#nybells summary'); g.locator('#nybells').scroll_into_view_if_needed()
            g.locator('#nybells').screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out', f'bells-{w}.png'))
            chk(n + ' no sideways scroll', g.evaluate('document.documentElement.scrollWidth<=innerWidth'))
        chk(n + ' no script errors', not err); c.close()
    b.close()
sys.exit(not ok)
