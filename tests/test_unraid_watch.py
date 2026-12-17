import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("flock"), reason="Unraid Linux")
def test_watch_transitions(tmp_path):
    script = Path(__file__).parents[1] / "deploy/unraid/vpn-watch.sh"
    code = script.read_text().replace("/run/eduhk-moodle-watch", '"$PWD/state"')
    code = code.replace("/usr/local/emhttp/webGui/scripts/notify", '"$PWD/notify"')
    fake = {
        "docker": 'if [[ $1 == ps ]]; then if [[ $STATUS != absent ]]; then echo abc; fi; else echo "$STATUS"; fi',
        "notify": 'echo "$*" >> calls',
    }
    for file, body in fake.items():
        path = tmp_path / file
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o700)
    for status in ("healthy", "starting", "unhealthy", "unhealthy", "stopped", "healthy", "healthy", "absent"):
        env = dict(os.environ, STATUS=status, PATH=f"{tmp_path}:{os.environ['PATH']}")
        subprocess.run(["bash", "-c", code], cwd=tmp_path, env=env, check=True)
    calls = (tmp_path / "calls").read_text().splitlines()
    assert len(calls) == 2
    assert "-i warning" in calls[0] and "-i normal" in calls[1]
    assert not (tmp_path / "state/last").exists()
