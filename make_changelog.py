#!/usr/bin/env python3
"""site/changelog.json -> the list in site/changelog/index.html. 26.12: both were edited by hand and the New Year bells were missing from the page.
usage: make_changelog.py [--check]   (--check: rc 1 when the page is out of date)"""
import html, json, os, re, sys
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site"); P = S + "/changelog/index.html"
old = open(P).read()
li = "\n".join(f'<li><time>{e["date"]}</time> {html.escape(e["en"], quote=False)}</li>' for e in json.load(open(S + "/changelog.json")))
new = re.sub(r"<ul>.*</ul>", lambda m: "<ul>\n" + li + "\n</ul>", old, count=1, flags=re.S)
if "--check" in sys.argv: sys.exit(new != old)
open(P, "w").write(new); print(li.count("<li>"), "entries")
