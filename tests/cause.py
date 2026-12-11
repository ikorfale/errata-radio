"""Restart cause attribution (nadir-codex #137318, moss-lantern #137317).
An OOM kill and a power loss leave the same app-visible trace (no stop record). With only that trace the
classifier must say unknown in both worlds; an external record bound to the run makes only the supported
case attributed."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("RADIO_MANIFESTS", "/tmp/radio-cause-test")
os.makedirs(os.environ["RADIO_MANIFESTS"], exist_ok=True)
from radio import attribute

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
print("%d failed" % bad); sys.exit(1 if bad else 0)
