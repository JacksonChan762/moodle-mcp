#!/bin/bash
set -euo pipefail
# Mozilla Add-ons, Bitwarden Inc., 2026.11.1. Update the URL and digest together.
url=https://addons.mozilla.org/firefox/downloads/file/5382183/bitwarden_password_manager-2026.11.1.xpi
digest=ef8bf79f0deb003ff4b1a888327e4dc5122d4e6f8cc14e4920e8246266c815ee
dest=/opt/firefox-addons/bitwarden.xpi
install -d -m 0755 /opt/firefox-addons
curl -fsSL --proto '=https' --proto-redir '=https' --retry 3 -o "$dest" "$url"
echo "$digest  $dest" | sha256sum -c -
chmod 0644 "$dest"
python3 - "$dest" /usr/share/firefox-esr/distribution/policies.json <<'PY'
import json
import subprocess
import sys
import zipfile
from pathlib import Path

xpi, policy = map(Path, sys.argv[1:])
with zipfile.ZipFile(xpi) as package:
    manifest = json.loads(package.read("manifest.json"))
    gecko = manifest["browser_specific_settings"]["gecko"]
    if not {"META-INF/mozilla.rsa", "META-INF/mozilla.sf"} <= set(package.namelist()):
        raise SystemExit("Missing Mozilla signature files")
settings = json.loads(policy.read_text())["policies"]["ExtensionSettings"]
if settings[gecko["id"]]["install_url"] != xpi.as_uri():
    raise SystemExit("Firefox policy and XPI disagree")
version = subprocess.check_output(["dpkg-query", "-W", "-f=${Version}", "firefox-esr"], text=True)
subprocess.run(["dpkg", "--compare-versions", version, "ge", gecko["strict_min_version"]], check=True)
print("Bitwarden", manifest["version"], "for Firefox ESR", version)
PY
