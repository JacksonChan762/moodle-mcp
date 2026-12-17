#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export MCP_UID="$(id -u)" MCP_GID="$(id -g)"
compose() { docker compose -f compose.yaml "$@"; }
case "${1:-help}" in
  setup)
    test "$MCP_UID" != 0 || { echo 'Run as your non-root Docker account.' >&2; exit 1; }
    test -c /dev/net/tun || { echo 'Missing /dev/net/tun' >&2; exit 1; }
    docker compose version
    mkdir -p runtime/{display,credentials}
    chmod 700 runtime runtime/{display,credentials}
    compose config -q
    compose up -d --build
    echo "SSH display socket: $PWD/runtime/display/display.sock"
    ;;
  token)
    test -d runtime/credentials || { echo 'Run setup first.' >&2; exit 1; }
    read -rs -p 'EdUHK Moodle mobile token (hidden): ' token </dev/tty
    echo >&2
    [[ $token =~ ^[a-zA-Z0-9]{20,64}$ ]] || { echo 'Invalid token format.' >&2; exit 1; }
    tmp=$(mktemp runtime/credentials/.new.XXXXXXXX)
    trap 'rm -f "$tmp"' EXIT
    printf '{"url":"https://moodle.eduhk.hk","token":"%s"}\n' "$token" > "$tmp"
    unset token
    mv -f "$tmp" runtime/credentials/config.json
    echo 'Token saved locally. Restart the Moodle stdio session to apply.'
    ;;
  mcp) exec docker compose -f compose.yaml exec -T moodle moodle-mcp ;;
  check) compose exec -T moodle moodle whoami ;;
  status)
    compose ps
    compose exec -T vpn python3 /opt/tunnel.py status
    ;;
  reload)
    # Stop only the supervised Connect Tunnel process group, never the MCP host.
    compose exec -T -u operatorct vpn bash -ec '
      pid=$(cat /tmp/ct-ui.pid)
      [[ $pid =~ ^[1-9][0-9]+$ && $pid -gt 1 ]]
      grep -aq "startctui" "/proc/$pid/cmdline"
      kill -TERM -- "-$pid"
    '
    echo 'Login window will reopen. Complete MFA if requested.'
    ;;
  restart) compose up -d --force-recreate vpn moodle ;;
  down) compose down ;;
  *) echo 'Usage: bash eduhk.sh setup|token|mcp|check|status|reload|restart|down' ;;
esac
