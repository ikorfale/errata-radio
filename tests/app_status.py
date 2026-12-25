#!/usr/bin/env python3
"""AzuraCast / SHOUTcast shaped status must agree with now.json and be contiguous. usage: app_status.py [BASE]"""
import json, sys, urllib.request
B = sys.argv[1] if len(sys.argv) > 1 else 'https://radio.errata.page'
def g(p):
    with urllib.request.urlopen(urllib.request.Request(B + p, headers={'User-Agent': 'errata-check'}), timeout=20) as r: return r.read()
J = lambda p: json.loads(g(p))
for _ in range(3):   # retry once if an hour turned between two requests
    n = J('/now.json'); s = J('/stats?sid=1&json=1'); pl = J('/played?sid=1&type=json'); a = J('/api/nowplaying'); a1 = J('/api/nowplaying/1')
    if J('/now.json')['movement_started_utc'] == n['movement_started_utc']: break
want = ' - '.join((n['movement'], n['key'], n['daypart_title']))
assert s['songtitle'] == want == pl[0]['title'] == a[0]['now_playing']['song']['title'] == a1['now_playing']['song']['title'], (want, s['songtitle'], pl[0])
assert a1['now_playing']['played_at'] == n['movement_started_utc'] and a1['playing_next']['played_at'] == n['next_movement_utc']
assert 0 <= a1['now_playing']['elapsed'] < 3600 and a1['now_playing']['elapsed'] + a1['now_playing']['remaining'] == 3600
ts = [x['playedat'] for x in pl]; assert len(ts) == 10 and all(x - y == 3600 for x, y in zip(ts, ts[1:])), ts
assert s['nexttitle'] == a1['playing_next']['song']['title'] != ''
assert want.encode() in g('/played.html')
art = a1['now_playing']['song']['art'].replace('https://radio.errata.page', B) if 'errata.page' in B else a1['now_playing']['song']['art']
with urllib.request.urlopen(urllib.request.Request(art, headers={'User-Agent': 'errata-check'}), timeout=20) as r: assert r.headers['Content-Type'].startswith('image/'), art
assert art.endswith(n['cover']), (art, n['cover'])
print('ok:', want, '| next:', s['nexttitle'], '|', len(ts), 'hours of history')
# 25.12: sid=2 and /sleep/ are Longwave Sleep, never the main station's title; the list has both; plain /stats is XML
import xml.etree.ElementTree as ET
for _ in range(3):
    z = J('/sleep/now.json'); w2 = ' - '.join((z['movement'], z['key'], z['daypart_title']))
    got = [g('/currentsong?sid=2').decode(), g('/sleep/currentsong').decode(), J('/stats?sid=2&json=1')['songtitle'], J('/played?sid=2&type=json')[0]['title'], J('/api/nowplaying/2')['now_playing']['song']['title']]
    if J('/sleep/now.json')['movement_started_utc'] == z['movement_started_utc']: break
assert set(got) == {w2}, (w2, got)
L = J('/api/nowplaying'); assert [(x['station']['id'], x['station']['listen_url'].rsplit('/', 1)[1]) for x in L] == [(1, 'stream.mp3'), (2, 'sleep.mp3')], L
for sid, path in ((1, '/stream.mp3'), (2, '/sleep.mp3')):
    x = ET.fromstring(g('/stats?sid=%d' % sid)); assert x.tag == 'SHOUTCASTSERVER' and x.findtext('STREAMPATH') == path
    assert J('/status-json.xsl?sid=%d' % sid)['icestats']['source']['listenurl'].endswith(path)
print('ok: second station', w2)
