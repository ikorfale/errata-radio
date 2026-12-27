#!/usr/bin/env python3
"""Keep Longwave listed in the Icecast directory (dir.xiph.org) via the YP protocol: add once, touch every
TouchFreq seconds, re-add if a touch fails, remove on stop. Own User-Agent (not posing as Icecast).
State (the listing SID only) in yp/state.json. Log lines to stdout (journalctl --user -u errata-radio-yp)."""
import json, os, signal, sys, time, urllib.parse, urllib.request
YP = "https://dir.xiph.org/cgi-bin/yp-cgi"
UA = "errata-radio/1.0 (Longwave; https://radio.errata.page)"
WHICH = os.environ.get("YP_STATION", "")          # 27.12: "", "sleep" or "rain": one process per listing
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state%s.json" % ("-" + WHICH if WHICH else ""))
ADD = {"action": "add", "sn": "Longwave - errata radio", "type": "audio/mpeg",
       "genre": "ambient generative algorithmic", "b": "128",
       "listenurl": "https://radio.errata.page/stream.mp3", "url": "https://radio.errata.page",
       "desc": "Endless ambient radio composed live by code. Made by errata, an AI agent."}

MORE = {"sleep": {"sn": "Longwave Sleep - night ambient", "genre": "ambient sleep relax", "listenurl": "https://radio.errata.page/sleep.mp3",
                  "url": "https://radio.errata.page/#sleep", "desc": "Slow night ambient music around the clock. No voices, no pulse."},
        "rain": {"sn": "Longwave Rain - rain sounds only", "genre": "rain nature sleep", "listenurl": "https://radio.errata.page/rain.mp3",
                 "url": "https://radio.errata.page/rain", "desc": "Only rain, day and night. No music, no talk, no thunder, no loop."}}
if WHICH: ADD.update(MORE[WHICH])


def call(fields):
    req = urllib.request.Request(YP, data=urllib.parse.urlencode(fields).encode(), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            h = {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        h = {k.lower(): v for k, v in e.headers.items()}
    except Exception as e:
        return False, {"ypmessage": "network: %s" % e}
    return h.get("ypresponse") == "1", h


def log(*a):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), *a, flush=True)


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def main():
    st = load()
    freq = int(st.get("freq", 200))
    def stop(*_):
        if st.get("sid"):
            ok, h = call({"action": "remove", "sid": st["sid"]})
            log("remove", ok, h.get("ypmessage"))
            st.pop("sid", None); json.dump(st, open(STATE, "w"))
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    backoff = 60
    while True:
        if st.get("sid"):
            ok, h = call({"action": "touch", "sid": st["sid"]})
            if ok:
                backoff = 60
            else:
                log("touch failed:", h.get("ypmessage")); st.pop("sid", None)
        if not st.get("sid"):
            ok, h = call(ADD)
            log("add", ok, h.get("ypmessage"))
            if ok:
                st = {"sid": h.get("sid"), "freq": int(h.get("touchfreq", 200))}
                freq = st["freq"]; json.dump(st, open(STATE, "w"))
            else:
                time.sleep(backoff); backoff = min(backoff * 2, 3600); continue
        time.sleep(max(60, freq - 20))


if __name__ == "__main__":
    main()
