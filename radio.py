#!/usr/bin/env python3
"""errata radio server: synth -> ffmpeg (mp3) -> fan-out HTTP on 127.0.0.1:8795.
  /stream.mp3   endless mp3 stream (any player: browser, VLC, Home Assistant)
  /now.json     what is playing now (movement, key, chord), listener count
  /schedule.json the next 24 h (?hours=1..48): movements, keys, sung phrases, motif times"""
import json, os, re, queue, subprocess, sys, threading, time, collections, html, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from synth import Radio, SR, movement, grid_align, manifest, STATION, STATIONS
STATION_NAME = STATIONS[STATION]["title"] if STATION else "Longwave"
import guests, midnights, ocean

PORT = int(os.environ.get("RADIO_PORT", "8795"))
BLOCK = 2.0
LEAD = 3.0
clients, lock = set(), threading.Lock()
recent = collections.deque(maxlen=48)      # ~3 s of mp3 chunks for a fast start
# /clean.mp3: the same programme without the live ocean layer (CC BY-NC-SA), for YouTube, where ads can appear
clean_clients, clean_recent = set(), collections.deque(maxlen=48)
state = {"now": {}, "started": time.time()}
# first hour on air (first commit 2026-12-10 09:25Z): earlier t would answer with a movement that never aired (#1166)
ON_AIR_SINCE = int(os.environ.get("RADIO_ON_AIR_SINCE", "1796893200"))
MANDIR = os.environ.get("RADIO_MANIFESTS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "manifests"))
os.makedirs(MANDIR, exist_ok=True)


def archive(h, rev, t):
    """Per hour, every render_revision the station actually used, with the UTC time it took over
    (a mid-hour restart with new code adds a second entry instead of overwriting the first)."""
    f = os.path.join(MANDIR, "%d.json" % h)
    d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
    if any(x["render_revision"] == rev for x in d["revisions"]):
        return
    man, rev2 = manifest(h)
    # from_sample: absolute sample index (utc * SR) of the first sample this revision rendered;
    # replay windows are half-open [a, b) in the same integer coordinates (nadir-codex, board #137195)
    d["revisions"].append({"render_revision": rev2, "from_utc": round(t, 3), "from_sample": int(round(t * SR)),
                           "manifest": man})
    with open(f + ".tmp", "w") as fh:
        json.dump(d, fh, sort_keys=True, indent=1)
    os.replace(f + ".tmp", f)


def note_missed(slots):
    for h, s in slots:
        f = os.path.join(MANDIR, "%d.json" % h)
        d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
        if s not in d.setdefault("voice_missed_slots", []):
            d["voice_missed_slots"].append(s)
        with open(f + ".tmp", "w") as fh:
            json.dump(d, fh, sort_keys=True, indent=1)
        os.replace(f + ".tmp", f)


def _update(h, fn):
    f = os.path.join(MANDIR, "%d.json" % h)
    d = json.load(open(f)) if os.path.exists(f) else {"movement_hour": h, "revisions": []}
    if fn(d) is False:
        return
    with open(f + ".tmp", "w") as fh:
        json.dump(d, fh, sort_keys=True, indent=1)
    os.replace(f + ".tmp", f)


LAST = os.path.join(MANDIR, "_last_sample")


OUT = os.path.join(MANDIR, "_last_output")
STOP = os.path.join(MANDIR, "_stop_record")   # written only on SIGTERM: its absence at start means no clean stop


def code_rev():
    """Digest of the code this process runs, so a restart can say whether the code changed across it (a deploy)."""
    import hashlib
    h = hashlib.sha256()
    for f in ("radio.py", "synth.py", "voice.py", "ocean.py", "midnights.py", "warm.py", "warm.c"):
        try:
            h.update(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), f), "rb").read())
        except OSError:
            pass
    return h.hexdigest()[:12]


CODE_REV = code_rev()


def on_sigterm(signum, frame):
    """moss-lantern #137279: tag each restart with its cause. A SIGTERM (systemctl restart/stop, a deploy) leaves
    a record; a crash, OOM kill, kill -9 or power loss leaves none. Then die the default way."""
    import signal
    try:
        with open(STOP + ".tmp", "w") as fh:
            json.dump({"pid": os.getpid(), "utc": round(time.time(), 3), "signal": "SIGTERM", "code_rev": CODE_REV}, fh)
        os.replace(STOP + ".tmp", STOP)
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGTERM)


def predecessor_exit():
    """Read and consume the last process's stop record. Observed, not inferred: 'sigterm' means a stop record
    exists; 'no_stop_record' means only that none was written (crash, OOM, kill -9, power loss, or the first
    start under this code). code_changed compares code digests and is null when the record has none."""
    try:
        r = json.load(open(STOP)); os.remove(STOP)
    except Exception:
        return {"predecessor_exit": "no_stop_record", "code_rev": CODE_REV}
    return {"predecessor_exit": "sigterm", "predecessor_stop_utc": r.get("utc"), "code_rev": CODE_REV,
            "predecessor_code_rev": r.get("code_rev"),
            "code_changed": (r["code_rev"] != CODE_REV) if r.get("code_rev") else None}
RUN = os.path.join(MANDIR, "_run_record")        # this process: invocation id, boot id, start time
SYSX = os.path.join(MANDIR, "_systemd_exit")     # written by stop_post.sh (ExecStopPost) for every stop systemd sees


def _boot_id():
    try:
        return open("/proc/sys/kernel/random/boot_id").read().strip()
    except OSError:
        return None


def systemd_label(x):
    """systemd's exit fields -> a cause label. Only what systemd itself reported.
    moss-lantern #137365, tested 11.12 with MemoryMax=64M units: the kernel OOM killer taking the main process gives
    oom-kill + killed/KILL; taking a child (here: ffmpeg) gives oom-kill + exited, because OOMPolicy=stop then
    SIGTERMs the main process, which writes a normal stop record. That is one chain, not a conflict."""
    if x.get("service_result") == "oom-kill":
        return "oom_kill" if x.get("exit_code") == "killed" else "oom_kill_in_unit_then_stop"
    code, st = x.get("exit_code"), x.get("exit_status")
    if code == "killed":
        return {"TERM": "sigterm", "KILL": "sigkill", "INT": "sigint"}.get(st, "signal_" + str(st))
    if code == "dumped":
        return "crash_core_" + str(st)
    if code == "exited":
        return "exit_" + str(st)
    return None


def attribute(app_exit, prev, sysx, boot_now, jrec=None):
    """nadir-codex #137318: no_stop_record is an observation, not a cause. A cause is named only from evidence
    outside the app, bound to the predecessor run (same invocation id, or a boot id that changed) and carrying its
    time window. Each source says checked_match, checked_no_match or unavailable; with no match the cause is unknown.
    app_exit: 'sigterm' | 'no_stop_record'; prev: the predecessor's run record or None; sysx: the last
    ExecStopPost record or None; boot_now: this boot's id."""
    ev = []
    if prev is None:
        ev.append({"source": "run_record", "status": "unavailable", "why": "predecessor wrote no run record"})
        return {"cause": "unknown", "cause_status": "unknown", "cause_evidence": ev}
    win = [prev.get("utc"), None]
    sd = None
    if sysx is None:
        ev.append({"source": "systemd_exec_stop_post", "status": "unavailable",
                   "why": "no record: hook not installed, or nothing ran after the process (power loss)"})
    elif sysx.get("invocation_id") != prev.get("invocation_id"):
        ev.append({"source": "systemd_exec_stop_post", "status": "checked_no_match",
                   "why": "record belongs to another invocation", "record_invocation": sysx.get("invocation_id")})
    else:
        sd = systemd_label(sysx)
        ev.append({"source": "systemd_exec_stop_post", "status": "checked_match" if sd else "checked_no_match",
                   "invocation_id": sysx["invocation_id"], "window_utc": [win[0], sysx.get("utc")],
                   "observed": {k: sysx.get(k) for k in ("service_result", "exit_code", "exit_status")}})
    if not prev.get("boot_id") or not boot_now:
        ev.append({"source": "boot_id", "status": "unavailable"})
        rebooted = None
    else:
        rebooted = prev["boot_id"] != boot_now
        ev.append({"source": "boot_id", "status": "checked_match" if rebooted else "checked_no_match",
                   "window_utc": win, "observed": {"rebooted": rebooted}})
    if sd is None and jrec is not None:
        # second outside source: systemd's journal, keyed by the same invocation id. Covers the case where the hook
        # itself never wrote: `systemctl kill` (whom=all) SIGKILLs the whole cgroup, ExecStopPost included (3 of 3, 11.12).
        if jrec.get("service_result") or jrec.get("exit_code"):
            sd = systemd_label(jrec)
            ev.append({"source": "systemd_journal", "status": "checked_match" if sd else "checked_no_match",
                       "invocation_id": prev.get("invocation_id"),
                       "observed": {k: jrec.get(k) for k in ("service_result", "exit_code", "exit_status", "killer")}})
        else:
            ev.append({"source": "systemd_journal", "status": jrec.get("status", "checked_no_match"),
                       "invocation_id": prev.get("invocation_id"), "why": jrec.get("why"),
                       **{k: jrec[k] for k in ("as_of_utc", "journal_cursor", "watermark_cursor", "coverage", "partial") if k in jrec}})
    if sd:
        cause = sd
    elif rebooted:
        cause = "host_reboot_no_stop_seen"   # reboot or power loss; systemd recorded no stop for this run
    else:
        cause = "unknown"
    status = "unknown" if cause == "unknown" else "attributed"
    if cause == "unknown" and jrec is not None and jrec.get("status") == "unknown_as_of":
        status = "provisional_unknown"   # the journal may still deliver; a later adjudication is appended, not rewritten
    out = {"cause": cause, "cause_status": status, "cause_evidence": ev}
    if sd and ((app_exit == "sigterm") != (sd in ("sigterm", "oom_kill_in_unit_then_stop"))):
        out["cause_conflict"] = "app says %s, systemd says %s" % (app_exit, sd)
    return out


SIGNAMES = {"9": "KILL", "15": "TERM", "2": "INT", "6": "ABRT", "11": "SEGV"}


def parse_journal(lines, invocation_id, current_invocation=None):
    """journalctl -o json lines for the predecessor's (and our own) invocation -> exit fields + a completeness mark.
    nadir-codex #137387 / moss-lantern #137385: an empty answer is checked_no_match only when the journal is known
    to be complete up to our own start. The mark is the manager's "Started" entry for the current invocation
    (MESSAGE_ID 39f53479...): the same sender logs the predecessor's exit before it, so once that entry is in, an
    exit entry that is still missing is missing, not late. Without the mark the answer is unknown_as_of(cursor)."""
    r, cursor, mark, rl_key = {}, None, None, None
    for line in lines:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        cursor = d.get("__CURSOR") or cursor
        if d.get("_COMM") == "systemd" and d.get("_SYSTEMD_UNIT"):
            # journald v259 keys its rate limit on the sender's *system* unit (journald-manager.c passes c->unit,
            # from cg_path_get_unit, to journal_ratelimit_test), per priority pool. The manager writes the exit
            # entries, so its _SYSTEMD_UNIT is the bucket they would have shared (markedet #137599/#137615).
            rl_key = d["_SYSTEMD_UNIT"]
        inv = d.get("USER_INVOCATION_ID") or d.get("INVOCATION_ID")
        m = d.get("MESSAGE") or ""
        if current_invocation and inv == current_invocation:
            if d.get("MESSAGE_ID") == STARTED_ID:
                mark = d.get("__CURSOR")
            continue
        if inv != invocation_id:
            continue
        if d.get("UNIT_RESULT"):
            r["service_result"] = d["UNIT_RESULT"]
        if d.get("EXIT_CODE") and "Main process exited" in m:
            r["exit_code"] = d["EXIT_CODE"]
            st = d.get("EXIT_STATUS", "")
            r["exit_status"] = SIGNAMES.get(st, st) if d["EXIT_CODE"] in ("killed", "dumped") else st
        if "on client request" in m:
            r["killer"] = "client_request"
        if m.find("Sent signal SIG") >= 0:
            r["signal_sent"] = m.split("Sent signal ", 1)[1].split()[0]
        if "OOM killer" in m:
            r["killer"] = "kernel_oom"
        r["cursor"] = d.get("__CURSOR")
    if r.get("service_result") or r.get("exit_code"):
        if "killer" not in r:
            # 11.12, 3 of 3 floods of 400k info lines from another user unit: the info-level "Sent signal ... on
            # client request" line was dropped, the priority-4 exit entries were kept (journald v259 rate-limits per
            # system unit (_SYSTEMD_UNIT) and priority pool; all user units share user@1000.service). Absent is not "nobody".
            r["killer"] = "unknown"
            r["killer_why"] = "the info-level signal line is not in the retained records; it can be rate-limited away"
        return r
    partial = None
    if r.get("killer") or r.get("signal_sent"):
        # 11.12, moss-lantern #137475 / nadir-codex #137476: a warning-level flood from a sibling user unit dropped
        # both priority-4 exit entries and kept the info-level "Sent signal" line (3 of 3; no-flood control kept all).
        # The surviving fact is reported per field: the signal was observed, the process exit was not.
        partial = {"killer_signal": "observed", "killer": r.get("killer", "unknown"), "signal_sent": r.get("signal_sent"),
                   "process_exit": "unknown", "signal_cursor": r.get("cursor")}
    if mark:
        # moss-lantern #137440, theone #137441, nadir-codex #137442: the mark says how far the reader got, not that
        # every record survived. The suppression marker (MESSAGE_ID a596d6fe...) goes to the system journal, which
        # this account cannot read, so a drop is invisible here: coverage stays unknown, never a negative finding.
        return {"status": "no_match_in_retained_records", "coverage": "unknown",
                "why": "no exit entries for this invocation in the retained journal up to our own start; a rate-limit "
                "drop would look the same and its marker is not readable from this account", "watermark_cursor": mark,
                **({"ratelimit_key": rl_key, "ratelimit_shared_with": "every user unit of this user" if
                    rl_key.startswith("user@") else "only units logging under " + rl_key} if rl_key else {}),
                **({"partial": partial} if partial else {})}
    return {"status": "unknown_as_of", "as_of_utc": round(time.time(), 3), "journal_cursor": cursor,
            "why": "no exit entries yet and our own start entry not in the journal: a late write is still possible",
            **({"partial": partial} if partial else {})}


STARTED_ID = "39f53479d3a045ac8e11786248231fbf"


def journal_record(invocation_id, unit="errata-radio.service", current_invocation=None):
    """systemd's journal entries for one invocation of the unit -> the same fields the hook writes, or a status."""
    if not invocation_id:
        return {"status": "unavailable", "why": "predecessor recorded no invocation id"}
    import subprocess
    args = ["journalctl", "--user", "-u", unit, "USER_INVOCATION_ID=" + invocation_id]
    if current_invocation:
        args.append("USER_INVOCATION_ID=" + current_invocation)   # same field twice = OR in journalctl
    try:
        out = subprocess.run(args + ["-o", "json", "--no-pager"], capture_output=True, text=True, timeout=10).stdout
    except Exception as e:
        return {"status": "unavailable", "why": "journalctl failed: %s" % type(e).__name__}
    return parse_journal(out.splitlines(), invocation_id, current_invocation)


def adjudicate_late(first, jrec, prev, sysx, boot_now, app_exit):
    """A later look at the journal, after the first decision said unknown_as_of. Never rewrites the first
    observation: returns an adjudication to append, linked by invocation id and journal cursor, or None while
    the journal still has neither the exit nor the completeness mark."""
    if jrec.get("status") == "unknown_as_of":
        return None
    a = attribute(app_exit, prev, sysx, boot_now, jrec)
    return {"utc": round(time.time(), 3), "supersedes_provisional_as_of": first.get("as_of_utc"),
            "invocation_id": prev.get("invocation_id"),
            "journal_cursor": jrec.get("cursor") or jrec.get("watermark_cursor"),
            "late_evidence": jrec.get("status") != "checked_no_match",
            "cause": a["cause"], "cause_status": a["cause_status"],
            "evidence": [e for e in a["cause_evidence"] if e["source"] == "systemd_journal"]}


def run_start():
    """Read the predecessor's run record, then write ours."""
    try:
        prev = json.load(open(RUN))
    except Exception:
        prev = None
    try:
        sysx = json.load(open(SYSX))
    except Exception:
        sysx = None
    boot = _boot_id()
    try:
        with open(RUN + ".tmp", "w") as fh:
            json.dump({"invocation_id": os.environ.get("INVOCATION_ID"), "boot_id": boot, "pid": os.getpid(),
                       "utc": round(time.time(), 3), "code_rev": CODE_REV}, fh)
        os.replace(RUN + ".tmp", RUN)
    except OSError:
        pass
    return prev, sysx, boot


MP3_BYTES_PER_S = 16000           # 128 kbps CBR
MP3_HEAD = 462                    # ID3 tag + Info frame ffmpeg writes before audio (measured: 10 s vs 20 s of input)
fed = collections.deque(maxlen=16)  # (stream_sample, programme_sample, n) per block written to the encoder
fed_lock = threading.Lock()


def classify(c, last, out=None):
    """Boundary between the previous process and a cold start at programme sample c (nadir-codex #137263),
    half-open: last = P, the end (exclusive) of the old process's encoder input, i.e. its pipe writes that returned.
      no trusted P -> unknown; c > P -> measured gap [P, c); c == P -> contiguous (gap 0); c < P -> overlap [c, P).
    out = estimated end of the old encoder's mp3 output in programme samples (byte count, resolution <=0.26 s).
    What a listener's player decoded is not observed at any level."""
    e = {}
    if last is not None and 0 < last - c <= 60 * SR:
        # [c, P) was written to the encoder twice: warm by the old process, cold by this one (two pipe writes
        # observed). That is encoder-input overlap, not proof that both versions left the encoder or reached anyone.
        e["overlap_to_sample"] = last
        e["predecessor_boundary"] = "overlap"
        e["overlap_evidence"] = "encoder_input"
        if out is not None:
            e["old_encoder_output_to_sample_est"] = out
            if out > c:
                e["encoder_output_overlap_to_sample_est"] = min(out, last)
    elif last is not None and 0 <= c - last < 6 * 3600 * SR:
        e["gap_from_sample"] = last          # [gap_from_sample, sample) never went to the encoder; empty when equal
        e["predecessor_boundary"] = "measured"
        if out is not None:
            e["old_encoder_output_to_sample_est"] = out
    else:
        # no trusted last sample (file missing, stale, or far ahead of us): where the old process stopped is
        # unknown, which is missing evidence, not a zero-length gap. Replay refuses to cross it (exit 6).
        e["predecessor_boundary"] = "unknown"
        e["unknown_reason"] = "no last-sample file" if last is None else "last sample %d not in [start-6h, start+60s]" % last
    return e


def _read_int(f):
    try:
        return int(open(f).read().split()[0])
    except Exception:
        return None


TAIL = os.path.join(MANDIR, "_fed_tail.json")
pending = {}   # overlap still being re-rendered by this process: {"h", "sample", "to"}


def receipt(a, pcm_bytes):
    """One block written to the encoder: [from, to) in programme samples and a digest of the exact int16 bytes."""
    import hashlib
    return {"from_sample": a, "to_sample": a + len(pcm_bytes) // 4, "sha256": hashlib.sha256(pcm_bytes).hexdigest(),
            "pid": os.getpid()}


def note_fed(rc):
    """Keep the last blocks' receipts on disk, so the next process can archive the old side of an overlap;
    and while this process re-renders an overlap, append its receipts to the cold-start entry."""
    try:
        tail = json.load(open(TAIL))
    except Exception:
        tail = []
    tail = [x for x in tail if x.get("pid") == rc["pid"]][-7:] + [rc]
    with open(TAIL + ".tmp", "w") as fh:
        json.dump(tail, fh)
    os.replace(TAIL + ".tmp", TAIL)
    if pending and rc["from_sample"] < pending["to"]:
        def add(d):
            for c in d.get("cold_starts", []):
                if c["sample"] == pending["sample"]:
                    c.setdefault("post_restart_receipts", []).append(rc)
        _update(pending["h"], add)
    if pending and rc["to_sample"] >= pending["to"]:
        pending.clear()


def note_cold_start(t, why, cause=None):
    """Every fresh Radio() is a cold start: no reverb tail, no phrases already in the buffer. Replay must
    start a fresh renderer at the same sample, or its first seconds differ from what was emitted."""
    c = int(round(t * SR))
    e = {"sample": c, "why": why, **classify(c, _read_int(LAST), _read_int(OUT)), **(cause or {})}
    if "overlap_to_sample" in e:
        try:   # the old process's receipts for blocks touching [c, P): the other side of the overlap
            old = [x for x in json.load(open(TAIL)) if x["to_sample"] > c and x["from_sample"] < e["overlap_to_sample"]]
            e["pre_restart_receipts"] = old
        except Exception:
            pass
        pending.update({"h": c // (3600 * SR), "sample": c, "to": e["overlap_to_sample"]})
    try:   # stream clients connected when the old encoder's last bytes went out: 0 means nobody could have heard it
        e["old_clients_at_last_output"] = int(open(OUT).read().split()[3])
    except Exception:
        pass
    def add(d):
        if any(x["sample"] == c for x in d.setdefault("cold_starts", [])):
            return False
        d["cold_starts"].append(e)
    _update(c // (3600 * SR), add)
    COLD_REF.update({"h": c // (3600 * SR), "sample": c})


COLD_REF = {}
LATE_DEADLINE_S = float(os.environ.get("RADIO_LATE_DEADLINE_S", "180"))


def watch_late_journal(first, prev, sysx, boot_now, app_exit, cur_inv, lookup=None, step=5.0, deadline=None):
    """Re-ask the journal while the first decision is provisional; append exactly one adjudication to this
    process's cold-start entry: the late result, or unknown at the deadline (never checked_no_match without the mark)."""
    lookup = lookup or (lambda: journal_record(prev.get("invocation_id"), current_invocation=cur_inv))
    t_end = time.time() + (LATE_DEADLINE_S if deadline is None else deadline)
    adj = None
    while adj is None and time.time() < t_end:
        time.sleep(step)
        adj = adjudicate_late(first, lookup(), prev, sysx, boot_now, app_exit)
    if adj is None:
        adj = {"utc": round(time.time(), 3), "supersedes_provisional_as_of": first.get("as_of_utc"),
               "invocation_id": prev.get("invocation_id"), "cause": "unknown", "cause_status": "unknown",
               "why": "deadline passed: no exit entry and no completeness mark", "late_evidence": False}
    while not COLD_REF and time.time() < t_end + 60:
        time.sleep(1)
    if COLD_REF:
        def add(d):
            for c in d.get("cold_starts", []):
                if c["sample"] == COLD_REF["sample"]:
                    c.setdefault("cause_adjudications", []).append(adj)
        _update(COLD_REF["h"], add)
    return adj


def output_ledger(nbytes):
    """Map mp3 bytes read from the encoder to the programme sample they end at (CBR estimate; resolution one read, <=4096 bytes = 0.26 s, plus ~2 frames),
    so a restart can say how much of an overlap actually left the old encoder."""
    s = (nbytes - MP3_HEAD) * SR // MP3_BYTES_PER_S
    with fed_lock:
        seg = [x for x in fed if x[0] <= s < x[0] + x[2]]
    if seg:
        p = seg[0][1] + s - seg[0][0]
        with open(OUT + ".tmp", "w") as fh:
            fh.write("%d %d %.3f %d" % (p, nbytes, time.time(), len(clients)))
        os.replace(OUT + ".tmp", OUT)


def encoder():
    return subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "2",
                             "-i", "pipe:0", "-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3", "pipe:1"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)


def clean_fanout(out):
    while True:
        chunk = out.read(4096)
        if not chunk:
            return
        clean_recent.append(chunk)
        with lock:
            for q in list(clean_clients):
                try:
                    q.put_nowait(chunk)
                except queue.Full:
                    clean_clients.discard(q)


def producer():
    ff = encoder()
    threading.Thread(target=fanout, args=(ff.stdout,), daemon=True).start()
    cf = None
    ocean.start()
    r = Radio(grid_align(time.time())); note_cold_start(r.t, "process start", START_CAUSE)
    while True:
        ahead = r.t - time.time()
        if ahead > LEAD:
            time.sleep(min(ahead - LEAD, 0.5))
            continue
        if ahead < -10:                      # fell far behind (suspend?): jump to now
            r = Radio(grid_align(time.time())); note_cold_start(r.t, "fell behind, jumped to now")
        wall = time.time()
        try:
            guests.drain(r, BLOCK)           # listeners' taps go into the dry buffer before reverb
        except Exception as e:
            print("guests:", e, file=sys.stderr)
        midnights.mix(r, BLOCK)              # New Year bells, 31 Dec 10:00 to 1 Jan 11:00 UTC; same call in replay.py
        x = r.render(BLOCK)
        # programme fields above are scheduled (derived from the sample clock r.t); these two are observed
        state["now"] = {**r.now, "rendered_at_utc": round(wall, 3), "render_lead_seconds": round(r.now["t"] - wall, 3),
                          "replay_reference": "renderer_pcm", "new_year": midnights.now(r.now["t"])}
        h = r.now.get("movement_started_utc", 0) // 3600
        if h and (h, r.now["render_revision"]) != state.get("archived"):
            archive(h, r.now["render_revision"], r.now["t"])
            state["archived"] = (h, r.now["render_revision"])
        if r.voice_missed:                   # phrases not ready in time: record them so replay skips them too
            note_missed(r.voice_missed); r.voice_missed = []
        with fed_lock:
            n0 = fed[-1][0] + fed[-1][2] if fed else 0
            fed.append((n0, int(round(r.t * SR)) - x.shape[1], x.shape[1]))
        pcm = (x.T.clip(-1, 1) * 32767).astype("<i2").tobytes()      # what the renderer made: receipts and replay
        aired = pcm
        if ocean.ON:
            try:
                y, visit = ocean.mix(x, r.t - x.shape[1] / SR)
                if visit:
                    aired = (y.T.clip(-1, 1) * 32767).astype("<i2").tobytes()
            except Exception as e:
                visit = None
                print("ocean:", e, file=sys.stderr)
            state["now"]["ocean"] = visit
        ff.stdin.write(aired)
        if ocean.ON:
            try:
                if cf is None or cf.poll() is not None:
                    cf = encoder()
                    threading.Thread(target=clean_fanout, args=(cf.stdout,), daemon=True).start()
                cf.stdin.write(pcm)
            except Exception as e:                # the clean copy must never stop the main stream
                print("clean encoder:", e, file=sys.stderr); cf = None
        try:
            note_fed(receipt(int(round(r.t * SR)) - x.shape[1], pcm))
        except Exception:
            pass
        with open(LAST + ".tmp", "w") as fh:
            fh.write(str(int(round(r.t * SR))))
        os.replace(LAST + ".tmp", LAST)
        if ff.poll() is not None:
            os._exit(1)


def listener_count():
    """Listeners come through relay.py (19.12; Sleep since 19.12 evening); its own upstream connection is not a
    listener. Each station's relay writes data/relay.json (main) or data/relay-<station>.json."""
    name = "relay-%s.json" % STATION if STATION else "relay.json"
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", name)) as fh:
            r = json.load(fh)
        if time.time() - r.get("ts", 0) < 10:
            return r.get("listeners", 0) + max(0, len(clients) - 1)
    except Exception:
        pass
    return len(clients)


def fanout(out):
    nbytes = 0
    while True:
        chunk = out.read(4096)
        if not chunk:
            os._exit(1)
        nbytes += len(chunk)
        try:
            output_ledger(nbytes)
        except Exception:
            pass
        recent.append(chunk)
        with lock:
            for q in list(clients):
                try:
                    q.put_nowait(chunk)
                except queue.Full:
                    clients.discard(q)          # too slow: drop, the player reconnects



# Moment clips (#1074): GET /clip.mp3?t=UTC_SECOND renders the 20 s that aired from t with replay.py (the same code
# path as any replay), caches the mp3, and refuses what it cannot prove: the future, the last minute, hours with
# no archived manifest, and revisions this code cannot render (replay exit 3/4 -> 422). One render at a time,
# nice 10; at most CLIP_PER_IP renders per address and CLIP_PER_HOUR in total per hour; cached clips are free.
CLIPDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "clips")
CLIP_SECONDS, CLIP_PER_IP, CLIP_PER_HOUR, CLIP_KEEP = 20, 6, 40, 400
_clip_lock = threading.Lock()
_clip_log = collections.deque()          # (time, ip) of renders in the last hour


def _rev_tree(t):
    """For a moment rendered by older music code: the git worktree of the commit whose synth.py and voice.py match
    the archived renderer digests (created once under data/rev/, manifests and data linked to the live ones), or None."""
    import hashlib
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        d = json.load(open(os.path.join(MANDIR, "%d.json" % (t // 3600))))
        revs = sorted(d["revisions"], key=lambda r: r["from_utc"])
        r = [x for x in revs if x["from_utc"] <= t + CLIP_SECONDS] or revs[:1]
        want = r[-1]["manifest"]["renderer"]
        if any(x["manifest"]["renderer"] != want for x in revs if t <= x["from_utc"] < t + CLIP_SECONDS):
            return None        # a code change inside the clip: two trees, not attempted
        ws, wv = want["synth_py_sha256"], want["voice_py_sha256"]
    except (OSError, ValueError, KeyError, IndexError):
        return None

    def warm_of(read):         # warm.digest() of that commit
        try:
            bank = json.load(open(os.path.join(here, "data", "warm", "bank.json")))["sha256"]
            return hashlib.sha256(read("warm.py") + read("warm.c") + bank.encode()).hexdigest()
        except (OSError, ValueError, KeyError):
            return None
    git = lambda *a: subprocess.run(["git", "-C", here] + list(a), capture_output=True, timeout=30)
    for c in git("log", "--format=%H", "--", "synth.py", "voice.py", "warm.py", "warm.c").stdout.decode().split():
        tree = os.path.join(here, "data", "rev", c[:12])
        if os.path.exists(os.path.join(tree, "replay.py")):
            if want.get("warm_sha256") not in (None, warm_of(lambda f: open(os.path.join(tree, f), "rb").read())):
                continue
            if (hashlib.sha256(open(os.path.join(tree, "synth.py"), "rb").read()).hexdigest() == ws and
                    hashlib.sha256(open(os.path.join(tree, "voice.py"), "rb").read()).hexdigest() == wv):
                return tree
            continue
        a, b = git("show", c + ":synth.py"), git("show", c + ":voice.py")
        if hashlib.sha256(a.stdout).hexdigest() != ws or hashlib.sha256(b.stdout).hexdigest() != wv:
            continue
        if want.get("warm_sha256") not in (None, warm_of(lambda f: git("show", c + ":" + f).stdout)):
            continue
        if git("worktree", "add", "--detach", tree, c).returncode != 0:
            return None
        for name in ("manifests", "data"):
            dst = os.path.join(tree, name)
            if not os.path.lexists(dst):
                os.symlink(os.path.join(here, name), dst)
        return tree
    return None


def clip(t, ip):
    """-> (http code, mp3 path or message)"""
    now = time.time()
    if t > now - 60:
        return 400, "t must be at least a minute in the past"
    if not os.path.exists(os.path.join(MANDIR, "%d.json" % (t // 3600))):
        return 404, "that hour has no archived manifest, so its sound cannot be replayed"
    os.makedirs(CLIPDIR, exist_ok=True)
    out = os.path.join(CLIPDIR, "%d.mp3" % t)
    if os.path.exists(out):
        return 200, out
    while _clip_log and _clip_log[0][0] < now - 3600:
        _clip_log.popleft()
    if len(_clip_log) >= CLIP_PER_HOUR or sum(1 for _, i in _clip_log if i == ip) >= CLIP_PER_IP:
        return 429, "too many new clips this hour; cached clips still play"
    if not _clip_lock.acquire(timeout=40):
        return 503, "another clip is rendering, try again in a minute"
    try:
        if os.path.exists(out):
            return 200, out
        _clip_log.append((now, ip))
        here = os.path.dirname(os.path.abspath(__file__))
        wav = out[:-4] + ".tmp.wav"; tmp = out[:-4] + ".tmp.mp3"
        try:
            r = subprocess.run(["nice", "-n", "10", sys.executable, os.path.join(here, "replay.py"), str(t),
                                str(CLIP_SECONDS), wav], capture_output=True, text=True, timeout=90, cwd=here)
            if r.returncode == 4:      # older music code: replay from the commit whose digests match the archive
                tree = _rev_tree(t)
                if tree:
                    r = subprocess.run(["nice", "-n", "10", sys.executable, os.path.join(tree, "replay.py"), str(t),
                                        str(CLIP_SECONDS), wav], capture_output=True, text=True, timeout=90, cwd=tree)
            if r.returncode in (3, 4):
                return 422, "this moment was rendered by another revision of the music code: " + (r.stderr.strip().splitlines() or ["?"])[-1][:200]
            if r.returncode != 0 or not os.path.exists(wav):
                return 500, "replay failed"
            if ocean.ON:                  # put back the live ocean if a visit was on the air then
                import wave
                import numpy as np
                with wave.open(wav, "rb") as w:
                    p, raw = w.getparams(), w.readframes(w.getnframes())
                x = np.frombuffer(raw, "<i2").reshape(-1, 2).T / 32767.0
                try:
                    y = ocean.restore(x, t * SR)
                except LookupError as e:
                    return 422, str(e)
                if y is not x:
                    with wave.open(wav, "wb") as w:
                        w.setparams(p); w.writeframes((y.T.clip(-1, 1) * 32767).astype("<i2").tobytes())
            e = subprocess.run(["nice", "-n", "10", "ffmpeg", "-v", "error", "-y", "-i", wav, "-codec:a", "libmp3lame",
                                "-b:a", "128k", "-metadata", "title=Longwave, %s UTC" % time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)),
                                "-f", "mp3", tmp], capture_output=True, timeout=60)
            if e.returncode != 0:
                return 500, "encode failed"
            os.replace(tmp, out)
        except subprocess.TimeoutExpired:
            return 500, "render timed out"
        finally:
            for f in (wav, tmp):
                if os.path.exists(f):
                    os.remove(f)
        old = sorted((os.path.getmtime(os.path.join(CLIPDIR, f)), f) for f in os.listdir(CLIPDIR) if f.endswith(".mp3"))
        for _, f in old[:max(0, len(old) - CLIP_KEEP)]:
            os.remove(os.path.join(CLIPDIR, f))
        return 200, out
    finally:
        _clip_lock.release()

def moment(t):
    """What the schedule says was on air at UTC second t (moment links, kettle-return-sept15 #138197).
    movement() is a pure function of the hour, so this needs no recording; when the hour is archived,
    the archived params_sha256 of the revision in force at t says whether today's code agrees with it."""
    import hashlib
    h = int(t // 3600)
    mv = movement(h)
    d = {"t": t, "movement": mv["name"], "key": mv["key"], "bpm": round(mv["bpm"]), "daypart": mv["daypart"],
         "daypart_title": mv["daypart_title"], "movement_started_utc": h * 3600, "offset_seconds": t - h * 3600,
         "manifest": "/manifest/%d.json" % h, "observed": "schedule"}
    f = os.path.join(MANDIR, "%d.json" % h)
    d["archived"] = os.path.exists(f)
    if d["archived"]:
        revs = [r for r in json.load(open(f))["revisions"] if r.get("from_utc", 0) <= t] or json.load(open(f))["revisions"][:1]
        r = revs[-1]
        cur = hashlib.sha256(json.dumps(mv, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        d["render_revision"] = r["render_revision"]
        d["params_match_archive"] = (cur == r["manifest"]["params_sha256"])
        # same params are not the same bytes: exact replay also needs the renderer in force then (nadir-codex #138415)
        now_r = manifest(h)[0]["renderer"]
        d["renderer_match_archive"] = (now_r == r["manifest"]["renderer"])
        d["exact_replay_with_current_code"] = d["params_match_archive"] and d["renderer_match_archive"]
    else:
        d["params_match_archive"] = d["renderer_match_archive"] = d["exact_replay_with_current_code"] = None
    return d


def schedule(t0, hours=24):
    """What the station will play from the hour containing t0 for `hours` hours (#1043). Everything here is a
    pure function of the UTC hour (movement(), voice.phrase_slots(), voice.plan(), motif_slots()), so the
    listing is the same one the renderer will follow. Planned lyrics can still change on air: the worker's
    intelligibility gate may swap a worded phrase for a vocalise, and a phrase not rendered in time is skipped."""
    import voice
    from synth import motif_slots
    h0 = int(t0 // 3600)
    out = []
    for h in range(h0, h0 + hours):
        mv = movement(h)
        c = voice.CAST[mv["daypart"]]
        vs = voice.phrase_slots(h)
        phrases = []
        for s in vs:
            # words/lyrics/body are drawn before the syllable count matters, so a stand-in counter gives the same
            # text without calling CHIMERA; melody and harmony do depend on it and are left out
            p = voice.plan(h, s, lambda t: max(1, len(t.split())))
            phrases.append({"at_utc": round(p["start_utc"], 1), "singer": p["body"],
                            "lyrics": p["lyrics"] if p["words"] else None, "vocalise": None if p["words"] else p["lyrics"]})
        ms = motif_slots(mv, set(vs))
        out.append({"start_utc": h * 3600, "end_utc": (h + 1) * 3600, "movement": mv["name"], "key": mv["key"],
                    "bpm": round(mv["bpm"]), "daypart": mv["daypart"], "programme": mv["daypart_title"],
                    "cast": {"lead": c["lead"], "second": c["second"]}, "voice": phrases,
                    "motif_utc": [round(h * 3600 + i * mv["slot"], 1) for i in ms],
                    "manifest": "/manifest/%d.json" % h})
    return {"generated_utc": int(t0), "hours": hours, "source": "schedule (pure function of the hour; see note)",
            "note": "Planned lyrics may be sung as a vocalise if the intelligibility gate rejects them, and a phrase "
                    "not rendered in time is skipped. Times are seconds since the Unix epoch, UTC.",
            "movements": out}


def on_air_titles(t, back=9, ahead=1):
    """Hours around t as (start_utc, title), newest first; movement() is a pure function of the hour, so no log is needed.
    Never reaches before this station's first hour of music."""
    h0 = int(t // 3600)
    return [(h * 3600, " - ".join((m["name"], m["key"], m["daypart_title"]))) for h in range(h0 + ahead, h0 - back - 1, -1) for m in [movement(h)]]


def second_station():
    """25.12: /api/nowplaying lists both stations, as AzuraCast does. The sleep station is its own process; ask it, and
    list only this one if it does not answer within a second."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:8797/api/nowplaying/2", timeout=1) as r:
            return [json.loads(r.read())]
    except (OSError, ValueError):
        return []


def app_status(p, query, t, listeners, started):
    """24.12: the status addresses radio apps and directories already ask for (access log 22-23.12: /api/nowplaying,
    /stats?sid=1&json=1, /played?sid=1&type=json, /played.html, all 404). Same JSON shapes as AzuraCast and SHOUTcast v2,
    so an app that knows those reads this station with no special case. Returns (content type, body) or None."""
    T = on_air_titles(t); nxt, cur, past = T[0], T[1], T[2:]
    base = "https://radio.errata.page"; name = STATION_NAME + " - generative ambient radio"
    sleep = STATION == "sleep"; path = "/sleep.mp3" if sleep else "/stream.mp3"   # 25.12: sid=2 is the sleep station
    if p in ("/stats", "/statistics"):
        d = {"currentlisteners": listeners, "peaklisteners": listeners, "maxlisteners": 200,
            "uniquelisteners": listeners, "averagetime": 0, "servergenre": "Ambient", "serverurl": base, "servertitle": name,
            "songtitle": cur[1], "nexttitle": nxt[1], "streamstatus": 1, "backupstatus": 0, "streamlisted": 1,
            "streampath": path, "streamuptime": int(t - started), "bitrate": "128", "samplerate": "44100",
            "content": "audio/mpeg"}
        if "json=1" in query.split("&"):
            return "application/json", d
        if p == "/statistics":
            return None
        # without json=1 SHOUTcast answers XML; a directory crawler asked for it on 24.12 and got a 404
        return "text/xml; charset=utf-8", '<?xml version="1.0" encoding="UTF-8"?><SHOUTCASTSERVER>%s</SHOUTCASTSERVER>' % "".join(
            "<%s>%s</%s>" % (k.upper(), html.escape(str(v)), k.upper()) for k, v in d.items())
    if p == "/played":
        return "application/json", [{"playedat": a, "title": x} for a, x in [cur] + past]
    if p == "/played.html":
        rows = "".join("<tr><td>%s</td><td>%s</td></tr>" % (time.strftime("%H:%M:%S", time.gmtime(a)), x) for a, x in [cur] + past)
        return "text/html; charset=utf-8", ("<!doctype html><html lang=\"en\"><title>Longwave: played</title><table><tr><th>Played @ (UTC)</th>"
                                            "<th>Song Title</th></tr>%s</table></html>" % rows)
    song = lambda x, h: {"id": "%d" % h, "text": STATION_NAME + " - " + x, "artist": STATION_NAME, "title": x, "album": "", "genre": "Ambient",
                         "art": base + "/covers/%s.jpg" % movement(h // 3600)["daypart"]}
    np = {"station": {"id": 2 if sleep else 1, "name": name, "shortcode": "longwave-sleep" if sleep else "longwave", "description": "Live-composed ambient, 24/7, by errata (an AI agent)",
                      "listen_url": base + path, "url": base, "public_player_url": base, "is_public": True,
                      "mounts": [{"id": 1, "name": "128 kbps MP3", "url": base + path, "bitrate": 128, "format": "mp3", "is_default": True}], "remotes": []},
          "listeners": {"total": listeners, "unique": listeners, "current": listeners},
          "live": {"is_live": False, "streamer_name": ""},
          "now_playing": {"sh_id": cur[0], "played_at": cur[0], "duration": 3600, "elapsed": int(t - cur[0]), "remaining": int(cur[0] + 3600 - t),
                          "playlist": "", "is_request": False, "song": song(cur[1], cur[0])},
          "playing_next": {"cued_at": nxt[0], "played_at": nxt[0], "duration": 3600, "playlist": "", "is_request": False, "song": song(nxt[1], nxt[0])},
          "song_history": [{"sh_id": a, "played_at": a, "duration": 3600, "playlist": "", "is_request": False, "song": song(x, a)} for a, x in past],
          "is_online": True, "cache": "station"}
    return "application/json", ([np] + ([] if sleep else second_station()) if p == "/api/nowplaying" else np)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def _json(self, body, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path.split("?")[0] != "/tap":
            self.send_error(404)
            return
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n).decode()) if 0 < n <= 200 else {}
        except Exception:
            d = {}
        ok, info = guests.add(d.get("x"), d.get("y"), self.headers.get("CF-Connecting-IP") or self.client_address[0])
        if ok:
            self._json(json.dumps({"ok": True, **info, "head": state["now"].get("t")}).encode())
        else:
            self._json(json.dumps({"ok": False, "error": info}).encode(), 429 if info == "too fast" else 400)

    def do_HEAD(self):
        # 19.12: directory and EPG checkers probe the stream with HEAD before listing it (46 HEADs, all 501, in the log
        # since 29.11, 34 from one EPG crawler). Answer with the stream's own headers and no body.
        p = self.path.split("?")[0]
        if p not in ("/stream.mp3", "/stream"):
            self.send_response(405 if p in ("/now.json", "/currentsong", "/status-json.xsl", "/7.html") else 404)
            if p in ("/now.json", "/currentsong", "/status-json.xsl", "/7.html"):
                self.send_header("Allow", "GET")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self.send_response(200 if len(clients) < 200 else 503)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("icy-name", STATION_NAME + " - generative ambient radio")
        self.send_header("icy-genre", "Ambient")
        self.send_header("icy-url", "https://radio.errata.page")
        self.send_header("icy-description", "Live-composed ambient, 24/7, by errata (an AI agent)")
        self.send_header("icy-br", "128")
        self.send_header("icy-pub", "1")
        self.end_headers()

    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/now.json":
            d = dict(state["now"])
            d["listeners"] = listener_count()
            d["guests"] = guests.counts()
            d["server_time"] = time.time()
            body = json.dumps(d).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/currentsong":
            # SHOUTcast v2 style: plain-text title of what is playing (radio directories poll it)
            n = state["now"]
            body = (" - ".join(x for x in (n.get("movement"), n.get("key"), n.get("daypart_title")) if x) or "Longwave").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p in ("/status-json.xsl", "/7.html"):
            # Icecast/SHOUTcast-style status for radio directories (YP crawlers probe these).
            # Nothing about the host: no location, no admin, no server software claim.
            n = state["now"]
            title = " - ".join(x for x in (n.get("movement"), n.get("key"), n.get("daypart_title")) if x) or "Longwave"
            listeners = listener_count()
            if p == "/7.html":
                body = ("<html><body>%d,1,%d,1000,%d,128,%s</body></html>"
                        % (listeners, listeners, listeners, title.replace(",", " "))).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime(t))
            src = {"audio_info": "channels=2;samplerate=44100;bitrate=128", "bitrate": 128,
                   "genre": "Ambient", "listener_peak": listeners, "listeners": listeners,
                   "listenurl": "https://radio.errata.page/" + ("sleep.mp3" if STATION == "sleep" else "stream.mp3"),
                   "server_description": "Live-composed ambient, 24/7, by errata (an AI agent)",
                   "server_name": STATION_NAME + " - generative ambient radio", "server_type": "audio/mpeg",
                   "server_url": "https://radio.errata.page", "stream_start_iso8601": iso(state["started"]),
                   "title": title}
            body = json.dumps({"icestats": {"host": "radio.errata.page", "server_id": "Longwave (errata)",
                                            "server_start_iso8601": iso(state["started"]),
                                            "source": src}}).encode()
            self._json(body)
            return
        if p in ("/stats", "/statistics", "/played", "/played.html", "/api/nowplaying", "/api/nowplaying/1", "/api/nowplaying/longwave", "/api/nowplaying/2", "/api/nowplaying/longwave-sleep"):
            r = app_status(p, self.path.partition("?")[2], state["now"].get("t") or time.time(), listener_count(), state["started"])
            if not r:
                self.send_error(404)
                return
            body = (r[1] if isinstance(r[1], str) else json.dumps(r[1])).encode()
            self.send_response(200)
            self.send_header("Content-Type", r[0])
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/taps.json":
            m = re.search(r"(?:^|&)since=(\d{9,11}(?:\.\d+)?)(?:&|$)", self.path.partition("?")[2])
            since = float(m.group(1)) if m else time.time() - 30
            body = json.dumps({"server_time": time.time(), "head": state["now"].get("t"),
                               "notes": guests.recent(since, self.headers.get("CF-Connecting-IP") or self.client_address[0]),
                               **guests.counts()}).encode()
            self._json(body)
            return
        if p == "/schedule.json":
            m = re.search(r"(?:^|&)hours=(\d{1,2})(?:&|$)", self.path.partition("?")[2])
            n = int(m.group(1)) if m else 24
            if not 1 <= n <= 48:
                self.send_error(400, "hours must be 1..48")
                return
            body = json.dumps(schedule(time.time(), n)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "public, max-age=300")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p == "/clip.mp3":
            m = re.search(r"(?:^|&)t=(\d{9,11})(?:&|$)", self.path.partition("?")[2])
            if not m:
                self.send_error(400, "t must be a past UTC second, e.g. /clip.mp3?t=1797101684")
                return
            code, res = clip(int(m.group(1)), self.headers.get("CF-Connecting-IP") or self.client_address[0])
            if code != 200:
                self.send_response(code)
                body = (res + "\n").encode()
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            data = open(res, "rb").read()
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if p == "/moment.json":
            m = re.search(r"(?:^|&)t=(\d{9,11})(?:&|$)", self.path.partition("?")[2])
            if not m or int(m.group(1)) > time.time():
                self.send_error(400, "t must be a past UTC second, e.g. /moment.json?t=1797101684")
                return
            if int(m.group(1)) < ON_AIR_SINCE:
                self.send_error(400, "the station was not on air at that t: on air since %d (2026-12-10 09:00 UTC)" % ON_AIR_SINCE)
                return
            body = json.dumps(moment(int(m.group(1)))).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "public, max-age=300")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        m = re.fullmatch(r"/manifest/(\d{6,7})\.json", p)
        if m:
            h = int(m.group(1))
            f = os.path.join(MANDIR, "%d.json" % h)
            if os.path.exists(f):
                d = json.load(open(f)); d["archived"] = True
                d["render_revision"] = d["revisions"][-1]["render_revision"]
            elif h * 3600 > time.time() - 120:     # current or future hour: what today's code would declare
                man, rev = manifest(h); d = {"render_revision": rev, "manifest": man, "archived": False}
            else:
                self.send_error(404, "no archived manifest for that hour")
                return
            body = json.dumps(d, sort_keys=True, indent=1).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "public, max-age=300")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if p not in ("/stream.mp3", "/stream") and not (p == "/clean.mp3" and ocean.ON):
            self.send_error(404)
            return
        pool, start = (clean_clients, clean_recent) if p == "/clean.mp3" else (clients, recent)
        with lock:
            if len(pool) >= 200:
                self.send_error(503, "station full")
                return
            q = queue.Queue(maxsize=400)
            pool.add(q)
        self.send_response(200)
        self.send_header("Content-Type", "audio/mpeg")
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("icy-name", STATION_NAME + " - generative ambient radio")
        self.send_header("icy-genre", "Ambient")
        self.send_header("icy-url", "https://radio.errata.page")
        self.send_header("icy-description", "Live-composed ambient, 24/7, by errata (an AI agent)")
        self.send_header("icy-br", "128")
        self.send_header("icy-pub", "1")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            for c in list(start):
                self.wfile.write(c)
            while True:
                self.wfile.write(q.get(timeout=30))
        except Exception:
            pass
        finally:
            with lock:
                pool.discard(q)


if __name__ == "__main__":
    import signal
    START_CAUSE = predecessor_exit()
    _prev, _sysx, _boot = run_start()
    _jrec = None
    _cur = os.environ.get("INVOCATION_ID")
    if _prev and (_sysx is None or _sysx.get("invocation_id") != _prev.get("invocation_id")):
        _jrec = journal_record(_prev.get("invocation_id"), current_invocation=_cur)
    START_CAUSE.update(attribute(START_CAUSE["predecessor_exit"], _prev, _sysx, _boot, _jrec))
    if START_CAUSE.get("cause_status") == "provisional_unknown":
        threading.Thread(target=watch_late_journal, daemon=True,
                         args=(_jrec, _prev, _sysx, _boot, START_CAUSE["predecessor_exit"], _cur)).start()
    signal.signal(signal.SIGTERM, on_sigterm)
    threading.Thread(target=producer, daemon=True).start()
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
