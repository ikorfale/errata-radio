"""02.01.2027: can a web page on another site read the stream titles? Needs a passing preflight and a readable icy-metaint.
usage: ~/venv/bin/python lab/radio/tests/browser_titles.py [stream|sleep|rain]"""
import sys
from playwright.sync_api import sync_playwright
st = sys.argv[1] if len(sys.argv) > 1 else 'stream'
JS = """async u => { const c = new AbortController(); const r = await fetch(u, {headers: {'Icy-MetaData': '1'}, signal: c.signal});
  const n = +r.headers.get('icy-metaint'); if (!n) { c.abort(); return {status: r.status, metaint: null}; }
  const rd = r.body.getReader(); let b = new Uint8Array(0);
  while (true) { const {value} = await rd.read(); const x = new Uint8Array(b.length + value.length); x.set(b); x.set(value, b.length); b = x;
    if (b.length > n && b.length >= n + 1 + b[n] * 16) break; }
  const t = new TextDecoder().decode(b.slice(n + 1, n + 1 + b[n] * 16)).replace(/\\0+$/, ''); c.abort(); return {status: r.status, metaint: n, title: t}; }"""
with sync_playwright() as p:
    try: b = p.chromium.launch()
    except Exception: b = p.chromium.launch(executable_path='/usr/bin/chromium')
    pg = b.new_page(); pg.goto('https://example.org/'); print(pg.evaluate(JS, f'https://radio.errata.page/{st}.mp3')); b.close()
