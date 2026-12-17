#!/bin/bash
# Supervise the UI locally. Only the official client handles authentication.
set -eu
delay=5
while :; do
  started=$SECONDS
  setsid startctui &
  pid=$!
  echo "$pid" > /tmp/ct-ui.pid
  wait "$pid" || true
  rm -f /tmp/ct-ui.pid
  if (( SECONDS - started >= 60 )); then delay=5; fi
  echo "Connect Tunnel closed. Reopening the login window in $delay seconds." >&2
  sleep "$delay"
  if (( delay < 60 )); then delay=$((delay * 2)); fi
done
