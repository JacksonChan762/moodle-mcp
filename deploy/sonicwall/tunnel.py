"""Loopback CONNECT for one Moodle origin. No external listener or HTTP decryption."""
import asyncio
import builtins
import contextlib
import ipaddress
import socket
import sys
from pathlib import Path

HOST = "moodle.eduhk.hk"
PORT = 18081
REQUEST = f"CONNECT {HOST}:443 HTTP/1.1".encode()


def device(root=Path("/sys/class/net")):
    active = []
    for entry in root.iterdir():
        if (entry / "tun_flags").exists() and int((entry / "tun_flags").read_text(), 0) & 1:
            if int((entry / "flags").read_text(), 0) & 1:
                active.append(entry.name)
    if len(active) != 1:
        raise OSError("Waiting for one active TUN. Check SonicWall login and MFA.")
    return active[0]


async def connect():
    loop = asyncio.get_running_loop()
    interface = device()
    addresses = await loop.getaddrinfo(HOST, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    for family, kind, proto, _, target in addresses:
        ip = ipaddress.ip_address(target[0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            continue
        sock = socket.socket(family, kind, proto)
        try:
            sock.setblocking(False)
            # Binding after connect could send the first packet outside the VPN.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode() + b"\0")
            await loop.sock_connect(sock, target)
            return await asyncio.open_connection(sock=sock)
        except OSError:
            sock.close()
        except BaseException:
            sock.close()
            raise
    raise OSError("No reachable public Moodle address through the tunnel")


async def copy(reader, writer):
    while data := await reader.read(65536):
        writer.write(data)
        await writer.drain()
    writer.write_eof()


async def handle(reader, writer):
    upstream = None
    try:
        async with asyncio.timeout(12):
            headers = await reader.readuntil(b"\r\n\r\n")
            if headers.split(b"\r\n", 1)[0] != REQUEST:
                writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                return
            remote, upstream = await connect()
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            await writer.drain()
        async with asyncio.TaskGroup() as group:
            group.create_task(copy(reader, upstream))
            group.create_task(copy(remote, writer))
    except (OSError, EOFError, asyncio.LimitOverrunError, builtins.ExceptionGroup):
        if upstream is None:
            writer.write(b"HTTP/1.1 503 Service Unavailable\r\nConnection: close\r\n\r\n")
    finally:
        if upstream:
            upstream.close()
        writer.close()


async def serve():
    server = await asyncio.start_server(handle, "127.0.0.1", PORT, limit=8192)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    if sys.argv[1:] == ["status"]:
        try:
            with contextlib.closing(socket.create_connection(("127.0.0.1", PORT), 2)):
                print("Local relay ready. Active TUN:", device())
        except OSError as exc:
            sys.exit(str(exc))
    else:
        asyncio.run(serve())
