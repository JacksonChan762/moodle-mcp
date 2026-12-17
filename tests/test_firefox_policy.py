import json
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_bitwarden_policy_is_local_and_does_not_force_unlock():
    policy = json.loads((ROOT / "deploy/sonicwall/policies.json").read_text())["policies"]
    assert policy["ExtensionSettings"] == {
        "{446900e4-71c2-419f-a6a7-df9c091e268b}": {
            "installation_mode": "normal_installed",
            "install_url": "file:///opt/firefox-addons/bitwarden.xpi",
        }
    }
    assert policy["OfferToSaveLogins"] is False
    assert policy["PasswordManagerEnabled"] is False


def test_firefox_storage_is_temporary():
    compose = (ROOT / "compose.yaml").read_text()
    vpn = compose.split("  moodle:", 1)[0]
    temp = vpn.split("    tmpfs:", 1)[1].split("    shm_size:", 1)[0]
    assert "/home/operatorct:uid=1000,gid=1000,mode=0700" in temp
    assert "runtime/credentials" not in vpn
    assert "-nosel" in (ROOT / "deploy/sonicwall/desktop.sh").read_text()
