#!/bin/bash
set -euo pipefail
test -c /dev/net/tun
export DISPLAY=:99
# The SSH account owns session/. Only its owner can traverse the directory.
rm -f /session/display.sock /tmp/.X99-lock /tmp/.X11-unix/X99
umask 077
socat UNIX-LISTEN:/session/display.sock,mode=0600,fork TCP4:127.0.0.1:5900 &
chown --reference=/session /session/display.sock 2>/dev/null || {
  sleep 1
  chown --reference=/session /session/display.sock
}
python3 /opt/tunnel.py &
runuser -u operatorct -- env DISPLAY=:99 HOME=/home/operatorct BROWSER=firefox-esr dbus-run-session -- bash -ec '
  Xvfb :99 -screen 0 1366x820x24 -nolisten tcp &
  for i in {1..30}; do xdpyinfo >/dev/null 2>&1 && break; sleep 0.3; done
  xdpyinfo >/dev/null
  openbox &
  x11vnc -display :99 -listen 127.0.0.1 -no6 -nosel -rfbport 5900 -forever -nopw -quiet &
  bash /opt/client.sh &
  wait -n
' &

wait -n
