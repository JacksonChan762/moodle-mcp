# EdUHK Moodle with SonicWall Connect Tunnel

This optional Linux deployment runs the official graphical client and the Moodle stdio service under one Compose project. Use it only for your own account on a trusted, institution-approved host. The host administrator can read the account session and Moodle token. If policy requires a managed endpoint, use that endpoint instead.

## Prepare the host

Use a dedicated non-root Docker account, Docker Engine with Compose v2.20+, Bash, OpenSSH, a local VNC viewer and Linux amd64 or arm64 with /dev/net/tun. The VPN container needs NET_ADMIN in its own network namespace. The Moodle container drops all capabilities. Neither service publishes a port, uses host networking or mounts the Docker socket. Keep the checkout private.

Run these commands at the repository root on the Docker host.

```sh
bash eduhk.sh setup
bash eduhk.sh token
```

Enter your Moodle mobile service token at the hidden prompt. This writes runtime/credentials/config.json with mode 0600. The Moodle container reads this directory without write access. The VPN container has no credential mount. Restart your Moodle stdio client after replacing a token. Never give the script a Microsoft password or MFA code.

The VPN image fetches EdUHK's Connect Tunnel 12.43.00281 Linux package and checks the appropriate SHA-256 before extracting it. These are pinned download digests, not vendor signatures. The build reproduces the installer permissions for the vendor's setuid AvConnect helper. If downloads change, review the new package and hashes before rebuilding. See [EdUHK OCIO](https://www.eduhk.hk/ocio/ssl-vpn-service).

## Sign in privately

On your trusted personal computer, replace the remote socket path below with the absolute path printed by setup. The SSH account must own the runtime directory and support Unix socket forwarding.

```sh
ssh -NT -o ExitOnForwardFailure=yes -L 127.0.0.1:15900:/absolute/path/runtime/display/display.sock USER@VPS
```

Open your VNC viewer on 127.0.0.1 TCP port 15900 (TigerVNC uses 127.0.0.1::15900). The display relies on SSH and the private socket permissions. It has no separate VNC password. Processes sharing the VPN namespace and local users on the viewing computer can reach the loopback listener, so keep both environments private. Close SSH forwarding after use.

In Connect Tunnel select sslvpn.eduhk.hk, verify the login page and complete Microsoft MFA yourself. Stop if certificate checks, device checks or institutional policy prevent sign-in. The client may require an interactive browser. This deployment has not been validated against the live university gateway.

On the Docker host, run the following checks.

```sh
bash eduhk.sh status
bash eduhk.sh check
```

Status checks the local relay and TUN only. Check makes one authenticated Moodle request and prints account details. Run it privately. A healthy TUN alone cannot prove that SSO or the Moodle token is valid.

## Bitwarden in Firefox ESR

Rebuild with `bash eduhk.sh setup` during a maintenance window. This can interrupt an existing VPN session. Run `bash eduhk.sh login` to see the SSH command. Open the private display, then run `bash eduhk.sh firefox` to open the extensions screen. Wait for Bitwarden to appear on first launch. Check `about:policies` for policy errors.

The image downloads [Bitwarden from Mozilla Add-ons](https://addons.mozilla.org/firefox/addon/bitwarden-password-manager/) during the build. The installer checks the SHA-256, extension ID and minimum Firefox version. Firefox verifies the signed XPI. The pinned build is 2026.11.1 and requires Firefox 141 or later. Update the installer URL and hash together when upgrading.

Use this only if you trust the NAS and its administrators with an unlocked vault. Prefer an account limited to the required login. Keep the vault locked until needed. Do not save a master password, MFA seed or vault credentials in Compose, scripts or the repository.

1. Sign in to the official extension yourself. Keep autofill on page load off. Choose a short vault timeout and disable automatic TOTP copying if you do not need clipboard fallback.
2. Start the official SonicWall sign-in. Check the Microsoft origin and the matching login entry. In Firefox, select the Bitwarden entry to trigger autofill. When prompted for a code, use the [integrated authenticator](https://bitwarden.com/help/integrated-authenticator/) with a TOTP-enabled account. Review and submit the sign-in yourself.
3. Lock the vault immediately after use and close the SSH forwarding session. The VNC clipboard is disabled. If SonicWall uses an embedded window or the Microsoft prompt requires number matching, Firefox cannot autofill that step. Use the official interactive method instead.

The Firefox and Connect Tunnel user home is a private tmpfs. Restarting or recreating the VPN container clears this home and requires a new sign-in. A VPN-only reload does not clear the browser. Closing VNC does not lock Bitwarden. The host may swap memory to disk. No vault credentials are provisioned by the image.

## Connect an MCP host

For a stdio launcher running under the same Docker account on the host, configure the absolute script path.

```json
{
  "mcpServers": {
    "moodle": {
      "command": "bash",
      "args": ["/absolute/path/eduhk.sh", "mcp"]
    }
  }
}
```

The launcher runs docker compose exec -T moodle moodle-mcp. The service waits for stdio launches. Closing a session ends that process. Configure the MCP host to start a fresh session if it disconnects. A remote or containerized hub needs an approved host-side launcher. Do not mount the Docker socket into a gateway to run this command. No SNI Gateway, external proxy, or Nextcloud changes are needed.

## Reload and recovery

| Command | Effect |
| --- | --- |
| bash eduhk.sh status | Show service state and local tunnel readiness |
| bash eduhk.sh reload | Interrupt current VPN traffic and reopen only the Connect Tunnel UI. Complete sign-in again if prompted |
| bash eduhk.sh restart | Recreate both containers after a namespace or desktop failure. Reopen the MCP session and sign in again |
| bash eduhk.sh down | Remove the containers. The token file stays on disk |

Docker restarts exited containers unless stopped. The local supervisor reopens a closed client with increasing delays. It never submits credentials. The health check inspects local state every five minutes by default. Set `VPN_HEALTH_INTERVAL=10m` in the project .env file to change it, then rerun setup. Two consecutive failures mark the VPN unhealthy. Use `bash eduhk.sh status` for an immediate check. No synthetic Moodle traffic, MFA automation, session extension or automatic retry of submissions occurs. An expired session can leave the UI open while the TUN is down. Reopen the display and sign in. New connections re-evaluate the tunnel after recovery. Check Moodle before repeating a submission interrupted by a disconnect.

## Network boundary and acceptance checks

The Moodle HTTPX client uses an internal HTTP CONNECT relay on loopback. It accepts only moodle.eduhk.hk on TCP 443. The relay uses system DNS in the VPN container, so DNS queries may use the host resolver. It accepts only public IPv4 answers and binds each destination socket to the single active TUN before connecting. It rejects missing or ambiguous interfaces. Internal DNS-only sites and private addresses are unsupported. HTTPS stays end to end. This constrains the configured Moodle client, not arbitrary processes or shell commands in the namespace.

Before regular use, verify that check fails without a VPN, succeeds after sign-in and fails again after disconnect. Run reload and repeat the check after reauthentication. Confirm that unrelated host services stay reachable. If the VPN container is replaced or a connection stays unhealthy, use restart to refresh the shared namespace. Do not remove the TUN binding to work around a failure.

For permanent removal, sign out, stop the services and remove the local token file. Docker image layers contain client software and should stay private.

## Optional Unraid User Scripts plugin

On the NAS, add a script in **Settings → User Scripts**. Paste the reviewed contents of [vpn-watch.sh](unraid/vpn-watch.sh) directly into the plugin. Use the custom schedule `*/5 * * * *` and enable Unraid notifications. The plugin runs on the host with Docker access. Do not run a mutable checkout as root or give the containers Docker socket access. The plugin monitors a running Compose project. It does not install Compose or set up the VPN for you.

The script checks the Docker health result every five minutes and sends one warning per outage and one notice on recovery. Initial startup and a removed project are silent. A stopped container triggers a warning. Missing Docker access causes a script error. The state resets on NAS reboot. Two failed five-minute health checks and the next scheduled poll can take about 15 minutes. Local health cannot identify an expired MFA session with certainty.

Run `bash eduhk.sh login` as the deployment account to print the SSH forwarding command. On your own device, open the forwarded display and complete the official Microsoft prompt using your registered method. If asked for a six-digit code, use your local Bitwarden extension to view it. No Bitwarden vault, TOTP seed or one-time code is read by the script. Run `bash eduhk.sh check` to verify Moodle after sign-in.
