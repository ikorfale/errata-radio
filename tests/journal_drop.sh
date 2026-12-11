#!/bin/bash
# Does a flood from one user unit drop another unit's exit entries?
# Usage: tests/journal_drop.sh PRIO [N_LINES]   PRIO 0-7; journald pools: 0-2 | 3 | 4 | 5+6 | 7 (v259)
# Starts a sentinel unit that sleeps, a flooder unit that prints N numbered lines at PRIO
# (via the <PRIO> prefix journald understands), kills the sentinel with SIGKILL during the
# flood, then counts what the journal kept: the flooder's lines and the manager's entries
# about the sentinel. Throwaway transient units only; nothing of the station is touched.
set -u
PRIO=${1:-4}; N=${2:-400000}
tag=jd$$_$RANDOM
# 11.12: the rate window is 30 s per (_SYSTEMD_UNIT key, pool), and every transient user unit shares the key
# user@1000.service. A second flood at the same pool within 30 s therefore keeps 0, whatever its unit name
# (measured at p2: 37,500 then 0, 5 s apart). Refuse back-to-back runs so that zero is not read as a result.
stamp=/tmp/journal_drop.last.$PRIO
if [ -f $stamp ] && [ $(( $(date +%s) - $(cat $stamp) )) -lt 35 ] && [ -z "${SAME_WINDOW:-}" ]; then
  echo "journal_drop: last p$PRIO flood was <35 s ago; its 30 s window is still spent. Wait, or SAME_WINDOW=1 to test that on purpose." >&2; exit 3
fi
sent=$tag-sentinel; fl=$tag-flood
prev=$(cat $stamp 2>/dev/null || echo none)   # previous flood at this pool (epoch), printed so readers see shared windows
date +%s > $stamp
since=$(date -u '+%Y-%m-%d %H:%M:%S')
systemd-run --user --quiet --unit=$sent -p MemoryMax=50M sleep 300
sleep 1
systemd-run --user --quiet --unit=$fl -p MemoryMax=200M \
  python3 -c "import sys
w=sys.stdout.write
for i in range($N): w('<$PRIO>flood %d\n' % i)
sys.stdout.flush()"
sleep ${KILL_AFTER:-0.5}
systemctl --user kill -s KILL $sent.service
sleep 4
systemctl --user reset-failed $sent.service 2>/dev/null
kept=$(journalctl --user -u $fl.service --since "$since" -o cat -p $PRIO..$PRIO 2>/dev/null | grep -c '^flood ')
# journald scales the burst by free journal space (burst_modulate, v259):
# burst = 10000 * (floor(log2(available)) - 16) / 4, available = min(MaxUse - used, fs_free - KeepFree),
# defaults MaxUse = min(10% of fs, 4 GiB), KeepFree = min(15% of fs, 4 GiB). Log the estimate with each run
# so a later "kept" that differs because the disk filled is not mistaken for a change in the pools.
exp=$(python3 - <<'PY'
import os,subprocess,re,math
st=os.statvfs('/var/log/journal'); size=st.f_blocks*st.f_frsize; free=st.f_bavail*st.f_frsize
out=subprocess.run(['journalctl','--disk-usage'],capture_output=True,text=True).stdout
m=re.search(r'([\d.]+)([KMGT])',out); used=float(m.group(1))*1024**'KMGT'.index(m.group(2)) *1024 if m else 0
G=1024**3; avail=min(min(size//10,4*G)-used, free-min(size*15//100,4*G))
b=10000*(int(math.log2(avail))-16)//4 if avail>2**16 else 0
print('journal_used=%.0fM available_est=%.2fG expected_burst=%d' % (used/2**20, avail/G, b))
PY
)
# 11.12 (markedet #137767): print the window this run counted in. With kept>0 the window opened at or before the first
# kept flood line; with kept=0 it was opened by an earlier run (prev_flood), so two runs sharing an allowance are visible.
w0=$(journalctl --user -u $fl.service --since "$since" -o short-unix -p $PRIO..$PRIO 2>/dev/null | grep -m1 ' flood ' | cut -d' ' -f1)
echo "prio=$PRIO flood_sent=$N flood_kept=$kept window_first_kept=${w0:-none} prev_flood=$prev $exp"
journalctl --user -u $sent.service --since "$since" -o json 2>/dev/null | python3 -c "
import sys,json
for l in sys.stdin:
    j=json.loads(l); print('  sentinel p%s: %s' % (j.get('PRIORITY'), j.get('MESSAGE','')[:90]))"
