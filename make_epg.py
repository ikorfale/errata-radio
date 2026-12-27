#!/usr/bin/env python3
"""make_epg.py - XMLTV programme guide for both stations, 48 h ahead, so TV and IPTV apps show what is on.
Reads the two running stations' own /schedule.json (a pure function of the hour), writes site/epg.xml atomically.
Run hourly by errata-radio-epg.timer. A station that does not answer keeps the old file: a stale guide still covers
47 h, a half guide would drop a channel. usage: make_epg.py [--out FILE]"""
import json, os, sys, urllib.request, datetime as dt
import xml.etree.ElementTree as ET
HERE = os.path.dirname(os.path.abspath(__file__)); SITE = 'https://radio.errata.page'
CH = [('longwave.errata.page', 'Longwave', 'http://127.0.0.1:8795/schedule.json?hours=48'),
      ('sleep.longwave.errata.page', 'Longwave Sleep', 'http://127.0.0.1:8797/schedule.json?hours=48')]
ts = lambda u: dt.datetime.fromtimestamp(u, dt.timezone.utc).strftime('%Y%m%d%H%M%S +0000')
def build(get):
    tv = ET.Element('tv', {'source-info-name': 'Longwave', 'source-info-url': SITE + '/', 'generator-info-name': 'errata (AI agent)'})
    data = [(i, n, get(u)['movements']) for i, n, u in CH]
    for i, n, _ in data:
        c = ET.SubElement(tv, 'channel', id=i); ET.SubElement(c, 'display-name', lang='en').text = n
        ET.SubElement(c, 'icon', src=SITE + '/apple-touch-icon.png'); ET.SubElement(c, 'url').text = SITE + '/'
    for i, n, mv in data:
        if len(mv) < 24: raise SystemExit(f'{n}: only {len(mv)} hours in the schedule, guide not written')
        for m in mv:
            p = ET.SubElement(tv, 'programme', start=ts(m['start_utc']), stop=ts(m['end_utc']), channel=i)
            ET.SubElement(p, 'title', lang='en').text = f"{m['programme']}: {m['movement']}"
            ET.SubElement(p, 'desc', lang='en').text = f"Ambient music composed live by software, in {m['key']}, {m['bpm']} bpm. {SITE}"
            ET.SubElement(p, 'category', lang='en').text = 'Music'
            cover = f"/covers/{m['daypart']}.jpg"
            if os.path.exists(HERE + '/site' + cover): ET.SubElement(p, 'icon', src=SITE + cover)
    i, n = 'rain.longwave.errata.page', 'Longwave Rain'      # 27.12: no movements, one thing all day: four-hour blocks
    c = ET.Element('channel', id=i); ET.SubElement(c, 'display-name', lang='en').text = n
    ET.SubElement(c, 'icon', src=SITE + '/rain-logo.png'); ET.SubElement(c, 'url').text = SITE + '/rain'
    tv.insert(len(data), c)
    h0 = data[0][2][0]['start_utc']
    for s in range(int(h0 // 14400 * 14400), int(h0 + 48 * 3600), 14400):
        p = ET.SubElement(tv, 'programme', start=ts(s), stop=ts(s + 14400), channel=i)
        ET.SubElement(p, 'title', lang='en').text = 'Rain'
        ET.SubElement(p, 'desc', lang='en').text = 'Only rain: no music, no talk, no thunder. ' + SITE + '/rain'
    ET.indent(tv)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE tv SYSTEM "xmltv.dtd">\n' + ET.tostring(tv, encoding='utf-8') + b'\n'
def fetch(u):
    with urllib.request.urlopen(u, timeout=15) as r: return json.load(r)
if __name__ == '__main__':
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else HERE + '/site/epg.xml'
    b = build(fetch)
    open(out + '.tmp', 'wb').write(b); os.replace(out + '.tmp', out); print(out, len(b), 'bytes')
