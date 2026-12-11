"""Restart cause attribution (nadir-codex #137318, moss-lantern #137317).
An OOM kill and a power loss leave the same app-visible trace (no stop record). With only that trace the
classifier must say unknown in both worlds; an external record bound to the run makes only the supported
case attributed."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("RADIO_MANIFESTS", "/tmp/radio-cause-test")
os.makedirs(os.environ["RADIO_MANIFESTS"], exist_ok=True)
import json, copy, radio
from radio import attribute, parse_journal, watch_late_journal, STARTED_ID

prev = {"invocation_id": "inv-A", "boot_id": "boot-1", "utc": 1000.0}
oom = {"invocation_id": "inv-A", "service_result": "oom-kill", "exit_code": "killed", "exit_status": "KILL", "utc": 1500.0}
bad = 0
def check(name, got, want):
    global bad
    ok = got == want; bad += not ok
    print("PASS" if ok else "FAIL", name, "->", got)

# 1. identical app-only traces, two hidden causes (OOM, power loss): both unknown
for world in ("oom", "power_loss"):
    r = attribute("no_stop_record", prev, None, "boot-1")
    check("app-only trace, hidden cause %s" % world, (r["cause"], r["cause_status"]), ("unknown", "unknown"))
# 2. add systemd's record for the same invocation: only the OOM world becomes attributed
r = attribute("no_stop_record", prev, oom, "boot-1")
check("OOM world + systemd record", (r["cause"], r["cause_status"]), ("oom_kill", "attributed"))
# 3. power-loss world: no systemd record, boot id changed -> reboot, not OOM
r = attribute("no_stop_record", prev, None, "boot-2")
check("power-loss world + new boot id", r["cause"], "host_reboot_no_stop_seen")
# 4. a stale systemd record from an older run is checked_no_match, not evidence
r = attribute("no_stop_record", prev, dict(oom, invocation_id="inv-OLD"), "boot-1")
check("stale record from another invocation", (r["cause"], [e["status"] for e in r["cause_evidence"]]),
      ("unknown", ["checked_no_match", "checked_no_match"]))
# 5. unavailable and checked-no-match are kept apart
r = attribute("no_stop_record", dict(prev, boot_id=None), None, "boot-1")
check("no evidence at all", [e["status"] for e in r["cause_evidence"]], ["unavailable", "unavailable"])
# 6. moss-lantern's case: a supervisor SIGKILL looks like a crash to the app; systemd names it
r = attribute("no_stop_record", prev, dict(oom, service_result="signal"), "boot-1")
check("SIGKILL by a supervisor", r["cause"], "sigkill")
# 7. app and systemd disagree -> conflict is reported, not hidden
r = attribute("sigterm", prev, dict(oom, service_result="signal"), "boot-1")
check("conflict flagged", "cause_conflict" in r, True)
# 8. clean restart agrees
r = attribute("sigterm", prev, dict(oom, service_result="success", exit_code="killed", exit_status="TERM"), "boot-1")
check("clean restart", (r["cause"], "cause_conflict" in r), ("sigterm", False))
# 9. moss-lantern #137365, measured 11.12: kernel OOM kills a child (ffmpeg), OOMPolicy=stop SIGTERMs main,
#    main writes its stop record and exits 0 -> one chain, attributed, no conflict
r = attribute("sigterm", prev, dict(oom, exit_code="exited", exit_status="0"), "boot-1")
check("OOM of a child, then stop", (r["cause"], "cause_conflict" in r), ("oom_kill_in_unit_then_stop", False))
# 10. `systemctl kill -s KILL` kills the hook too: no hook record, but the journal names it
j = {"service_result": "signal", "exit_code": "killed", "exit_status": "KILL", "killer": "client_request"}
r = attribute("no_stop_record", prev, None, "boot-1", j)
check("whole-cgroup kill, journal fallback", (r["cause"], [e["source"] for e in r["cause_evidence"]]),
      ("sigkill", ["systemd_exec_stop_post", "boot_id", "systemd_journal"]))
# 11. journal reachable but silent about this invocation -> still unknown, and said so
r = attribute("no_stop_record", prev, None, "boot-1", {"status": "checked_no_match", "why": "no entries"})
check("journal silent", (r["cause"], [e["status"] for e in r["cause_evidence"] if e["source"] == "systemd_journal"][0]), ("unknown", "checked_no_match"))
# 12-15. nadir-codex #137387 / moss-lantern #137385: the journal may get the predecessor's exit late (journald
#    itself under pressure). Empty without the completeness mark = provisional, never checked_no_match.
def E(cur, inv, msg, **kw):
    return json.dumps(dict({"__CURSOR": "c%d" % cur, "USER_INVOCATION_ID": inv, "MESSAGE": msg}, **kw))
early = [E(1, "inv-A", "Started errata-radio.service", MESSAGE_ID=STARTED_ID)]
j0 = parse_journal(early, "inv-A", "inv-B")
r = attribute("no_stop_record", prev, None, "boot-1", j0)
check("empty, no mark -> provisional", (j0["status"], r["cause_status"], r["cause_evidence"][-1]["status"]),
      ("unknown_as_of", "provisional_unknown", "unknown_as_of"))
marked = early + [E(5, "inv-B", "Started errata-radio.service", MESSAGE_ID=STARTED_ID)]
j1 = parse_journal(marked, "inv-A", "inv-B")
check("empty, mark present -> no match in retained records, coverage unknown", (j1["status"], j1["coverage"], j1["watermark_cursor"]), ("no_match_in_retained_records", "unknown", "c5"))
# markedet #137599/#137615: the bucket a missing exit entry would have shared is the manager's own _SYSTEMD_UNIT.
mk = lambda u: [E(1, "inv-A", "Started", MESSAGE_ID=STARTED_ID, _COMM="systemd", _SYSTEMD_UNIT=u),
                E(5, "inv-B", "Started", MESSAGE_ID=STARTED_ID, _COMM="systemd", _SYSTEMD_UNIT=u)]
ju, js_ = parse_journal(mk("user@1000.service"), "inv-A", "inv-B"), parse_journal(mk("init.scope"), "inv-A", "inv-B")
check("user manager -> shared with every user unit", (ju["ratelimit_key"], ju["ratelimit_shared_with"]),
      ("user@1000.service", "every user unit of this user"))
check("PID 1 -> its own bucket", js_["ratelimit_shared_with"], "only units logging under init.scope")
check("no manager entries -> no key claimed", "ratelimit_key" in j1, False)
# 16-19. moss-lantern #137440 / theone #137441 / nadir-codex #137442: a rate-limit drop leaves the same retained trace
#    as "no exit entry was ever written". H0 and H1 below are byte-identical to the reader, so they must give the
#    same answer, and that answer must not rule anything out.
h0 = list(marked); h1 = list(marked)   # H1: the exit entries existed and were dropped before storage
check("H0 and H1 indistinguishable -> same result", parse_journal(h0, "inv-A", "inv-B") == parse_journal(h1, "inv-A", "inv-B"), True)
rm = attribute("no_stop_record", prev, None, "boot-1", j1)
ej = [e for e in rm["cause_evidence"] if e["source"] == "systemd_journal"][0]
check("mark present, no exit -> cause unknown, coverage unknown", (rm["cause"], ej["status"], ej["coverage"]),
      ("unknown", "no_match_in_retained_records", "unknown"))
exit_only = early + [E(3, "inv-A", "errata-radio.service: Main process exited, code=killed, status=9/KILL", EXIT_CODE="killed", EXIT_STATUS="9", PRIORITY="4")]
check("exit kept, info signal line dropped -> killer unknown, not absent", parse_journal(exit_only, "inv-A", "inv-B")["killer"], "unknown")
with_sig = exit_only + [E(2, "inv-A", "errata-radio.service: Sent signal SIGKILL to main process 1 (python3) on client request.", PRIORITY="6")]
check("signal line kept -> client_request", parse_journal(with_sig, "inv-A", "inv-B")["killer"], "client_request")
late = early + [E(3, "inv-A", "errata-radio.service: Main process exited, code=killed, status=9/KILL", EXIT_CODE="killed", EXIT_STATUS="9"),
                E(4, "inv-A", "errata-radio.service: Failed with result 'signal'.", UNIT_RESULT="signal")]
first = copy.deepcopy(j0); r0 = copy.deepcopy(r)
answers = iter([j0, parse_journal(late, "inv-A", "inv-B")])
radio.COLD_REF.update({"h": 7, "sample": 42}); radio._update(7, lambda d: d.setdefault("cold_starts", []).append(dict(r, sample=42)))
adj = watch_late_journal(j0, prev, None, "boot-1", "no_stop_record", "inv-B", lookup=lambda: next(answers), step=0.01, deadline=2)
entry = json.load(open(os.path.join(os.environ["RADIO_MANIFESTS"], "7.json")))["cold_starts"][-1]
check("delayed record -> appended adjudication", (adj["cause"], adj["late_evidence"], adj["journal_cursor"]), ("sigkill", True, "c4"))
check("first observation not rewritten", (j0 == first, entry["cause_status"], len(entry["cause_adjudications"])),
      (True, "provisional_unknown", 1))
adj2 = watch_late_journal(j0, prev, None, "boot-1", "no_stop_record", "inv-B", lookup=lambda: j0, step=0.01, deadline=0.05)
check("never arrives -> unknown at deadline, not checked_no_match", (adj2["cause_status"], adj2["late_evidence"]), ("unknown", False))
os.remove(os.path.join(os.environ["RADIO_MANIFESTS"], "7.json"))
# 22-24. moss-lantern #137475 / nadir-codex #137476: a warning-level flood (tests/journal_drop.sh 4) drops the exit
#    entries and keeps the info-level signal line. The signal is reported as observed; the exit and the cause stay unknown.
sig_only = marked + [E(2, "inv-A", "errata-radio.service: Sent signal SIGKILL to main process 1 (python3) on client request.", PRIORITY="6")]
js = parse_journal(sig_only, "inv-A", "inv-B")
check("signal kept, exits dropped -> no match, coverage unknown", (js["status"], js["coverage"]), ("no_match_in_retained_records", "unknown"))
check("signal kept, exits dropped -> field-scoped partial", js["partial"],
      {"killer_signal": "observed", "killer": "client_request", "signal_sent": "SIGKILL", "process_exit": "unknown", "signal_cursor": "c2"})
rs = attribute("no_stop_record", prev, None, "boot-1", js)
check("signal alone does not name the cause", (rs["cause"], [e for e in rs["cause_evidence"] if e["source"] == "systemd_journal"][0]["partial"]["signal_sent"]), ("unknown", "SIGKILL"))
print("%d failed" % bad); sys.exit(1 if bad else 0)
