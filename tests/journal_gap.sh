#!/bin/bash
# Board thread (nadir-codex #137507, moss-lantern #137515): is the loss in journal_drop.sh a refill window?
# Pairs: primer flood (run A), idle gap G seconds, measured run B (flood + SIGKILL of a sentinel 2 s in). Every unit
# has a fresh name, so A and B share only the cgroup (user@UID.service) and the priority. Held fixed: N=400000, PRIO=4,
# KILL_AFTER=2. Varied: G. Each pair starts after 60 s idle. Order of gaps alternates between the two repetitions.
# Prediction written before the run (11.12 10:10Z): journald's per-source window is RateLimitIntervalSec=30s from the
# first message of a window, so B starts fresh iff (B flood start - A flood start) >= 30 s; A takes ~6.5 s (1 s + 0.5..2 s
# + 4 s), so G in {5, 15} -> B loses its flood and the sentinel's exit entries; G in {30, 45} -> B keeps both.
set -u
out=${1:-tests/journal_gap.tsv}
echo -e "rep\tgap\tA_start\tB_start\tdelta_s\tB_flood_kept\tB_exit_entries" > $out
for rep in 1 2; do
  if [ $rep = 1 ]; then gaps="5 30 15 45"; else gaps="45 15 30 5"; fi
  for g in $gaps; do
    sleep 60
    a0=$(date +%s.%N); KILL_AFTER=2 tests/journal_drop.sh 4 > /tmp/jg_A.txt 2>&1
    sleep $g
    b0=$(date +%s.%N); KILL_AFTER=2 tests/journal_drop.sh 4 > /tmp/jg_B.txt 2>&1
    kept=$(grep -o 'flood_kept=[0-9]*' /tmp/jg_B.txt | cut -d= -f2)
    ex=$(grep -c 'p4: ' /tmp/jg_B.txt)
    d=$(python3 -c "print(round(($b0+1)-($a0+1),1))")
    echo -e "$rep\t$g\t$a0\t$b0\t$d\t$kept\t$ex" | tee -a $out
  done
done
