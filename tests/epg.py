"""Guide check: both channels in the playlist exist in the guide, hours are contiguous, 'now' is covered and agrees with now.json."""
import re, sys, json, time, urllib.request, datetime as dt, xml.etree.ElementTree as ET
B = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page'
g = lambda p: urllib.request.urlopen(urllib.request.Request(B + p, headers={'User-Agent': 'errata-check'}), timeout=20).read()
tv = ET.fromstring(g('/epg.xml')); ids = {c.get('id') for c in tv.findall('channel')}
want = set(re.findall(r'tvg-id="([^"]+)"', g('/tv.m3u').decode())); assert want == ids, (want, ids)
P = lambda s: dt.datetime.strptime(s, '%Y%m%d%H%M%S %z').timestamp(); now = time.time()
for ch, np in (('longwave.errata.page', '/now.json'), ('sleep.longwave.errata.page', '/sleep/now.json')):
    ps = [p for p in tv.findall('programme') if p.get('channel') == ch]
    assert all(a.get('stop') == b.get('start') for a, b in zip(ps, ps[1:])), 'gap in ' + ch
    cur = [p for p in ps if P(p.get('start')) <= now < P(p.get('stop'))]; assert len(cur) == 1, ch
    n = json.loads(g(np)); t = cur[0].findtext('title'); assert t == f"{n['daypart_title']}: {n['movement']}", (t, n['daypart_title'], n['movement'])
    print('ok', ch, len(ps), 'hours, now:', t)
