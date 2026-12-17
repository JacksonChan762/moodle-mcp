"""Exercise the Linux relay with synthetic interfaces and local sockets only."""
import asyncio
import importlib.util
import socket
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

pytestmark = pytest.mark.skipif(sys.version_info < (3, 11) or sys.platform != "linux", reason="Debian relay")
spec = importlib.util.spec_from_file_location("tunnel", Path(__file__).parents[1] / "deploy/sonicwall/tunnel.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)


def test_device_lifecycle(tmp_path):
    (tmp_path / "eth0").mkdir()
    with pytest.raises(OSError):
        relay.device(tmp_path)
    for name in ("tun0", "tun1"):
        iface = tmp_path / name
        iface.mkdir()
        (iface / "tun_flags").write_text("0x1001")
        (iface / "flags").write_text("0x1")
        if name == "tun0":
            assert relay.device(tmp_path) == name
    with pytest.raises(OSError):
        relay.device(tmp_path)
    (iface / "flags").write_text("0x0")
    assert relay.device(tmp_path) == "tun0"


def test_bind_failure_stops_before_connect():
    async def exercise():
        loop = asyncio.get_running_loop()
        info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("1.1.1.1", 443))]
        with (patch.object(relay, "device", return_value="tun0"),
              patch.object(loop, "getaddrinfo", return_value=info),
              patch.object(loop, "sock_connect") as connect,
              patch.object(socket, "socket") as factory):
            factory.return_value.setsockopt.side_effect = OSError
            with pytest.raises(OSError):
                await relay.connect()
            factory.return_value.setsockopt.assert_called_once_with(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b"tun0\0")
            connect.assert_not_called()
    asyncio.run(exercise())


def test_local_connect_reload_and_recovery():
    async def exercise():
        async def echo(r, w):
            w.write(await r.readexactly(4))
            await w.drain()
            w.close()

        server = await asyncio.start_server(relay.handle, "127.0.0.1", 0)
        target = await asyncio.start_server(echo, "127.0.0.1", 0)

        async def request(line):
            r, w = await asyncio.open_connection(*server.sockets[0].getsockname())
            w.write(line + b"\r\n\r\n")
            status = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 2)
            if b"200" in status:
                w.write(b"test")
                assert await asyncio.wait_for(r.readexactly(4), 2) == b"test"
            w.close()
            await w.wait_closed()
            return status

        async with server, target:
            with patch.object(relay, "connect", new_callable=AsyncMock) as dial:
                assert b"403" in await request(b"CONNECT example.org:443 HTTP/1.1")
                dial.assert_not_called()
                dial.side_effect = OSError
                assert b"503" in await request(relay.REQUEST)
                dial.side_effect = None
                dial.return_value = await asyncio.open_connection(*target.sockets[0].getsockname())
                assert b"200" in await request(relay.REQUEST)
    asyncio.run(exercise())
