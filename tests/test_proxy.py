from __future__ import annotations

import asyncio
import contextlib
import struct
import unittest
from typing import Optional

from linkbridge.proxy import HttpProxy, SocksProxy, split_host_port


class FakeUpstream:
    """A tiny stand-in for the phone's tethering proxy."""

    def __init__(self) -> None:
        self.server: Optional[asyncio.AbstractServer] = None
        self.port = 0
        self.requests: list[bytes] = []

    async def start(self) -> None:
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            raw = await reader.readuntil(b"\r\n\r\n")
            self.requests.append(raw)
            if raw.startswith(b"CONNECT"):
                writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                await writer.drain()
                while True:
                    data = await reader.read(4096)
                    if not data:
                        break
                    if data.startswith((b"GET ", b"POST ", b"HEAD ")):
                        # The phone proxy tunnels plain HTTP through CONNECT;
                        # act like the origin server behind it.
                        self.requests.append(data)
                        writer.write(
                            b"HTTP/1.1 200 OK\r\n"
                            b"Content-Length: 5\r\n"
                            b"Connection: close\r\n\r\n"
                            b"hello"
                        )
                        await writer.drain()
                        break
                    writer.write(data)
                    await writer.drain()
            else:
                writer.write(
                    b"HTTP/1.1 200 OK\r\n"
                    b"Content-Length: 5\r\n"
                    b"Connection: close\r\n\r\n"
                    b"hello"
                )
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()


async def start_server(handler) -> tuple[asyncio.AbstractServer, int]:
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    return server, port


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.upstream = FakeUpstream()
        await self.upstream.start()

    async def asyncTearDown(self) -> None:
        await self.upstream.stop()

    async def test_http_connect_tunnel(self) -> None:
        proxy = HttpProxy("127.0.0.1", self.upstream.port)
        server, port = await start_server(proxy.handle)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(
                b"CONNECT example.test:443 HTTP/1.1\r\n"
                b"Host: example.test:443\r\n\r\n"
            )
            await writer.drain()
            header = await reader.readuntil(b"\r\n\r\n")
            self.assertIn(b"200", header)

            writer.write(b"ping")
            await writer.drain()
            self.assertEqual(await reader.readexactly(4), b"ping")
            writer.close()
            await writer.wait_closed()
        finally:
            server.close()
            await server.wait_closed()

    async def test_http_plain_request(self) -> None:
        proxy = HttpProxy("127.0.0.1", self.upstream.port)
        server, port = await start_server(proxy.handle)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(
                b"GET http://example.test/ HTTP/1.1\r\n"
                b"Host: example.test\r\n\r\n"
            )
            await writer.drain()
            response = await reader.read()
            self.assertIn(b"200 OK", response)
            self.assertTrue(response.endswith(b"hello"))
            writer.close()
            await writer.wait_closed()
        finally:
            server.close()
            await server.wait_closed()

    async def test_socks5_connect(self) -> None:
        proxy = SocksProxy("127.0.0.1", self.upstream.port)
        server, port = await start_server(proxy.handle)
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"\x05\x01\x00")
            await writer.drain()
            self.assertEqual(await reader.readexactly(2), b"\x05\x00")

            host = b"example.test"
            writer.write(
                b"\x05\x01\x00\x03" + bytes([len(host)]) + host + struct.pack("!H", 443)
            )
            await writer.drain()
            reply = await reader.readexactly(10)
            self.assertEqual(reply[0:2], b"\x05\x00")

            writer.write(b"ping")
            await writer.drain()
            self.assertEqual(await reader.readexactly(4), b"ping")
            writer.close()
            await writer.wait_closed()
        finally:
            server.close()
            await server.wait_closed()

    def test_split_host_port(self) -> None:
        self.assertEqual(split_host_port("example.com:443"), ("example.com", 443))
        self.assertEqual(split_host_port("example.com"), ("example.com", 80))
        self.assertEqual(split_host_port("[::1]:8080"), ("::1", 8080))
        self.assertEqual(split_host_port("::1"), ("::1", 80))


if __name__ == "__main__":
    unittest.main()
