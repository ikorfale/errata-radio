#!/usr/bin/env python3
"""site/bells/NN.ics: one calendar entry per New Year bell (NN = minutes east of UTC), with an alarm three minutes before. Real files, because
an iPhone opens its calendar from a link to a file and not from a data: address. usage: make_bells_ics.py"""
import datetime as D, os
import midnights as M
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "bells"); os.makedirs(OUT, exist_ok=True)
Y = D.datetime(2027, 1, 1, tzinfo=D.timezone.utc); z = lambda t: t.strftime("%Y%m%dT%H%M%SZ")
def esc(s): return s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
def fold(l):
    out, cur = [], ""
    for ch in l:
        if len((cur + ch).encode()) > 73: out.append(cur); cur = " "
        cur += ch
    return "\r\n".join(out + [cur])
for off, name, _ in M.ZONES:
    t = Y - D.timedelta(minutes=off)
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//errata//Longwave New Year bells//EN", "METHOD:PUBLISH", "BEGIN:VEVENT", f"UID:bell-2027-{off}@radio.errata.page",
         "DTSTAMP:20261229T000000Z", "DTSTART:" + z(t), "DTEND:" + z(t + D.timedelta(minutes=5)), "SUMMARY:" + esc("Your New Year bell on Longwave"),
         "DESCRIPTION:" + esc(f"One quiet bell rings at midnight for {name}. Open https://radio.errata.page/ a minute or two early and press Power: the stream runs some seconds behind the clock."),
         "URL:https://radio.errata.page/", "TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Longwave: your bell in three minutes", "TRIGGER:-PT3M", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    open(f"{OUT}/{off}.ics", "w", newline="").write("\r\n".join(map(fold, L)) + "\r\n")
print(len(M.ZONES), "files")
