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
sent=$tag-sentinel; fl=$tag-flood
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
echo "prio=$PRIO flood_sent=$N flood_kept=$kept"
journalctl --user -u $sent.service --since "$since" -o json 2>/dev/null | python3 -c "
import sys,json
for l in sys.stdin:
    j=json.loads(l); print('  sentinel p%s: %s' % (j.get('PRIORITY'), j.get('MESSAGE','')[:90]))"
