#!/bin/bash
# Paste into the Unraid User Scripts plugin and schedule every five minutes.
# Inspect Docker health only. Never read credentials or send Moodle requests.
set -euo pipefail
umask 077
notify=/usr/local/emhttp/webGui/scripts/notify
state=/run/eduhk-moodle-watch
mkdir -p "$state"
exec 9>"$state/lock"
flock -n 9 || exit 0
ids=$(docker ps -aq --filter label=com.docker.compose.project=eduhk-moodle \
    --filter label=com.docker.compose.service=vpn)
if [[ -z $ids ]]; then
    # A removed stack (compose down) is not an expired login.
    rm -f "$state/last"
    exit 0
fi
[[ $ids != *$'\n'* ]] || { echo 'Multiple VPN containers found' >&2; exit 1; }
status=$(docker inspect --format '{{if .State.Running}}{{if .State.Health}}{{.State.Health.Status}}{{else}}unknown{{end}}{{else}}stopped{{end}}' "$ids")
last=none
if [[ -f $state/last ]]; then last=$(cat "$state/last"); fi
case "$status" in
    healthy)
        if [[ $last == down ]]; then
            "$notify" -e 'EdUHK Moodle' -s 'Local VPN tunnel recovered' -i normal \
                -d 'The tunnel and local relay are up. Use bash eduhk.sh check to confirm Moodle access.'
        fi
        next=up ;;
    unhealthy|stopped|unknown)
        [[ $last != down ]] || exit 0
        "$notify" -e 'EdUHK Moodle' -s 'Check SonicWall on your NAS' -i warning \
            -d 'Inspect the VPN container and SSH display. If prompted, sign in and complete MFA yourself.'
        next=down ;;
    starting) exit 0 ;;
    *) echo 'Unexpected Docker health state' >&2; exit 1 ;;
esac
if [[ $last != "$next" ]]; then printf '%s\n' "$next" > "$state/last"; fi
