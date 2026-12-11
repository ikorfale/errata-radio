#!/bin/sh
# ExecStopPost hook (nadir-codex #137318, moss-lantern #137317): systemd's own account of how the main process ended,
# written outside the app, so it exists after a crash, OOM kill or kill -9 too (not after power loss: nothing runs then).
# Bound to the run by INVOCATION_ID; radio.py reads it at the next start.
d="${1:-${RADIO_MANIFESTS:-$(dirname "$0")/manifests}}"
printf '{"invocation_id":"%s","service_result":"%s","exit_code":"%s","exit_status":"%s","utc":%s,"boot_id":"%s"}\n' \
  "$INVOCATION_ID" "$SERVICE_RESULT" "$EXIT_CODE" "$EXIT_STATUS" "$(date +%s.%N | cut -c1-14)" "$(cat /proc/sys/kernel/random/boot_id)" \
  > "$d/_systemd_exit.tmp" && mv "$d/_systemd_exit.tmp" "$d/_systemd_exit"
