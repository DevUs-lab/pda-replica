"""Local HTTP and SOCKS front-ends that relay through the phone's proxy.

The phone runs a standard HTTP proxy with ``CONNECT`` support. This module
exposes that proxy locally in two shapes:

* an HTTP proxy on ``--http-port`` so browsers/tools can use ``http_proxy`` /
  ``https_proxy``;
* a SOCKS5 (and minimal SOCKS4/4a) proxy on ``--socks-port`` for tools that
  only speak SOCKS.

Both front-ends tunnel through the phone with an HTTP ``CONNECT`` request, so
only one upstream protocol has to be understood.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import logging
import struct
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

LOG = logging.getLogger("linkbridge.proxy")

MAX_HEADER = 64 * 1024
CHUNK = 64 * 1024


class ProxyError(RuntimeError):
    """A client request could not be satisfied."""


def split_host_port(target: str, default_port: int = 80) -> Tuple[str, int]:
    """Split ``host:port`` / ``[v6]:port`` into a ``(host, port)`` tuple."""
    target = target.strip()
    if target.startswith("["):
        end = target.find("]")
        if end == -1:
            raise ProxyError(f"invalid IPv6 target: {target}")
        host = target[1:end]
        rest = target[end + 1 :]
        port = int(rest[1:]) if rest.startswith(":") and rest[1:] else default_port
        return host, port
    if target.count(":") == 1:
        host, _, raw_port = target.partition(":")
        try:
            return host, int(raw_port) if raw_port else default_port
        except ValueError as exc:
            raise ProxyError(f"invalid port in {target!r}") from exc
    if ":" in target:
        # Bare IPv6 address without a port.
        return target, default_port
    return target, default_port


def parse_headers(raw: bytes) -> Tuple[str, List[Tuple[str, str]]]:
    """Parse a raw HTTP header block into a start line and header pairs."""
    text = raw.decode("latin-1")
    head, _, _ = text.partition("\r\n\r\n")
    lines = head.split("\r\n")
    if not lines or not lines[0]:
        raise ProxyError("empty request")
    headers: List[Tuple[str, str]] = []
    for line in lines[1:]:
        if not line:
            continue
        name, separator, value = line.partition(":")
        if not separator:
            continue
        headers.append((name.strip(), value.strip()))
    return lines[0], headers


def header_map(headers: List[Tuple[str, str]]) -> Dict[str, str]:
    return {name.lower(): value for name, value in headers}


def _status_code(raw: bytes) -> int:
    line = raw.split(b"\r\n", 1)[0]
    parts = line.split()
    if len(parts) < 2:
        raise ProxyError(f"malformed status line: {line!r}")
    try:
        return int(parts[1])
    except ValueError as exc:
        raise ProxyError(f"malformed status code: {line!r}") from exc


async def _read_header(reader: asyncio.StreamReader) -> bytes:
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
    except asyncio.IncompleteReadError as exc:
        raise ProxyError("connection closed before headers were complete") from exc
    except asyncio.LimitOverrunError as exc:
        raise ProxyError("header block is too large") from exc
    if len(raw) > MAX_HEADER:
        raise ProxyError("header block is too large")
    return raw


async def _open_upstream_tunnel(
    upstream_host: str, upstream_port: int, target: str, timeout: float = 15.0
) -> Tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    """Ask the phone proxy to CONNECT to ``target`` and return the socket."""
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(upstream_host, upstream_port), timeout=timeout
    )
    try:
        writer.write(
            f"CONNECT {target} HTTP/1.1\r\n"
            f"Host: {target}\r\n"
            f"Proxy-Connection: keep-alive\r\n\r\n".encode("latin-1")
        )
        await writer.drain()
        response = await asyncio.wait_for(_read_header(reader), timeout=timeout)
        code = _status_code(response)
        if code != 200:
            raise ProxyError(f"upstream proxy refused {target}: {response[:80]!r}")
        return reader, writer
    except Exception:
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
        raise


async def _pipe(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    try:
        while True:
            data = await reader.read(CHUNK)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        with contextlib.suppress(Exception):
            if writer.can_write_eof():
                writer.write_eof()


async def _relay(
    client_reader: asyncio.StreamReader,
    client_writer: asyncio.StreamWriter,
    upstream_reader: asyncio.StreamReader,
    upstream_writer: asyncio.StreamWriter,
) -> None:
    """Shuttle bytes in both directions until both sides close."""
    tasks = [
        asyncio.create_task(_pipe(client_reader, upstream_writer)),
        asyncio.create_task(_pipe(upstream_reader, client_writer)),
    ]
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        with contextlib.suppress(Exception):
            upstream_writer.close()
        with contextlib.suppress(Exception):
            await upstream_writer.wait_closed()


async def _copy_body(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    headers: Dict[str, str],
    *,
    response: bool,
) -> None:
    """Stream a request/response body according to its framing headers."""
    transfer_encoding = headers.get("transfer-encoding", "").lower()
    if "chunked" in transfer_encoding:
        while True:
            line = await reader.readuntil(b"\r\n")
            writer.write(line)
            size_text = line.split(b";", 1)[0].strip()
            try:
                size = int(size_text, 16)
            except ValueError as exc:
                raise ProxyError(f"invalid chunk size: {line!r}") from exc
            if size:
                data = await reader.readexactly(size + 2)  # payload + CRLF
                writer.write(data)
            await writer.drain()
            if size == 0:
                # Consume optional trailer headers up to the blank line.
                while True:
                    trailer = await reader.readuntil(b"\r\n")
                    writer.write(trailer)
                    await writer.drain()
                    if trailer == b"\r\n":
                        break
                return

    content_length = headers.get("content-length")
    if content_length is not None:
        try:
            remaining = int(content_length)
        except ValueError as exc:
            raise ProxyError(f"invalid content-length: {content_length!r}") from exc
        while remaining > 0:
            data = await reader.read(min(CHUNK, remaining))
            if not data:
                break
            remaining -= len(data)
            writer.write(data)
            await writer.drain()
        return

    if response:
        # No framing information: the body runs until the server closes.
        while True:
            data = await reader.read(CHUNK)
            if not data:
                return
            writer.write(data)
            await writer.drain()


class HttpProxy:
    """Minimal HTTP proxy that forwards everything through the phone."""

    def __init__(self, upstream_host: str, upstream_port: int) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            await self._handle(reader, writer)
        except (ProxyError, ConnectionError, TimeoutError, asyncio.IncompleteReadError) as exc:
            LOG.debug("http proxy connection ended: %s", exc)
            with contextlib.suppress(Exception):
                writer.write(
                    b"HTTP/1.1 502 Bad Gateway\r\n"
                    b"Content-Length: 0\r\n"
                    b"Connection: close\r\n\r\n"
                )
                await writer.drain()
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - defensive
            LOG.exception("unexpected error in HTTP proxy")
        finally:
            with contextlib.suppress(Exception):
                writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        raw = await _read_header(reader)
        start_line, headers = parse_headers(raw)
        parts = start_line.split()
        if len(parts) < 2:
            raise ProxyError(f"malformed request line: {start_line!r}")
        method, target = parts[0], parts[1]
        version = parts[2] if len(parts) > 2 else "HTTP/1.1"
        lower_headers = header_map(headers)

        if method.upper() == "CONNECT":
            await self._handle_connect(target, reader, writer)
            return

        await self._handle_plain(method, target, version, headers, lower_headers, reader, writer)

    async def _handle_connect(
        self, target: str, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        upstream_reader, upstream_writer = await _open_upstream_tunnel(
            self.upstream_host, self.upstream_port, target
        )
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        await _relay(reader, writer, upstream_reader, upstream_writer)

    async def _handle_plain(
        self,
        method: str,
        target: str,
        version: str,
        headers: List[Tuple[str, str]],
        lower_headers: Dict[str, str],
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        if not target.lower().startswith(("http://", "https://")):
            host = lower_headers.get("host")
            if not host:
                raise ProxyError("origin-form request without a Host header")
            target = f"http://{host}{target}"

        parts = urlsplit(target)
        host = parts.hostname
        if not host:
            raise ProxyError(f"request without a host: {target!r}")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        path = parts.path or "/"
        if parts.query:
            path = f"{path}?{parts.query}"

        upstream_reader, upstream_writer = await _open_upstream_tunnel(
            self.upstream_host, self.upstream_port, f"{host}:{port}"
        )
        try:
            # The phone proxy only speaks CONNECT, so the request goes into the
            # tunnel in origin form, exactly as if the browser talked to the
            # server directly.
            lines = [f"{method} {path} {version}"]
            for name, value in headers:
                if name.lower() in {
                    "proxy-connection",
                    "connection",
                    "proxy-authorization",
                    "keep-alive",
                }:
                    continue
                lines.append(f"{name}: {value}")
            lines.append("Connection: close")
            upstream_writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin-1"))
            await upstream_writer.drain()

            await _copy_body(reader, upstream_writer, lower_headers, response=False)

            response_header = await _read_header(upstream_reader)
            _, response_headers = parse_headers(response_header)
            writer.write(response_header)
            await writer.drain()
            await _copy_body(
                upstream_reader,
                writer,
                header_map(response_headers),
                response=True,
            )
        finally:
            with contextlib.suppress(Exception):
                upstream_writer.close()
            with contextlib.suppress(Exception):
                await upstream_writer.wait_closed()


class SocksProxy:
    """SOCKS5 proxy (plus SOCKS4/4a) tunnelled through the phone."""

    def __init__(self, upstream_host: str, upstream_port: int) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port

    async def handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            version = await reader.readexactly(1)
            if version == b"\x05":
                await self._handle_socks5(reader, writer)
            elif version == b"\x04":
                await self._handle_socks4(reader, writer)
            else:
                raise ProxyError(f"unsupported SOCKS version {version!r}")
        except (ProxyError, ConnectionError, TimeoutError, asyncio.IncompleteReadError) as exc:
            LOG.debug("socks proxy connection ended: %s", exc)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - defensive
            LOG.exception("unexpected error in SOCKS proxy")
        finally:
            with contextlib.suppress(Exception):
                writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _handle_socks5(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nmethods = (await reader.readexactly(1))[0]
        methods = await reader.readexactly(nmethods)
        if b"\x00" not in methods:
            writer.write(b"\x05\xff")
            await writer.drain()
            return
        writer.write(b"\x05\x00")
        await writer.drain()

        request = await reader.readexactly(4)
        version, command, _reserved, address_type = request
        if version != 5:
            raise ProxyError("bad SOCKS5 request")
        if command != 0x01:
            await self._socks5_reply(writer, 0x07)
            return

        if address_type == 0x01:
            host = str(ipaddress.IPv4Address(await reader.readexactly(4)))
        elif address_type == 0x03:
            length = (await reader.readexactly(1))[0]
            host = (await reader.readexactly(length)).decode("idna")
        elif address_type == 0x04:
            host = str(ipaddress.IPv6Address(await reader.readexactly(16)))
        else:
            await self._socks5_reply(writer, 0x08)
            return

        port = struct.unpack("!H", await reader.readexactly(2))[0]
        target = f"{host}:{port}"
        try:
            upstream_reader, upstream_writer = await _open_upstream_tunnel(
                self.upstream_host, self.upstream_port, target
            )
        except (ProxyError, OSError, asyncio.TimeoutError):
            await self._socks5_reply(writer, 0x05)
            return

        await self._socks5_reply(writer, 0x00)
        await _relay(reader, writer, upstream_reader, upstream_writer)

    @staticmethod
    async def _socks5_reply(writer: asyncio.StreamWriter, code: int) -> None:
        writer.write(b"\x05" + bytes([code]) + b"\x00\x01" + b"\x00" * 6)
        await writer.drain()

    async def _handle_socks4(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        command = (await reader.readexactly(1))[0]
        port = struct.unpack("!H", await reader.readexactly(2))[0]
        raw_ip = await reader.readexactly(4)
        # Skip the user id (NUL terminated).
        while (await reader.readexactly(1)) != b"\x00":
            pass

        if raw_ip[:3] == b"\x00\x00\x00" and raw_ip[3] != 0:
            host_bytes = bytearray()
            while True:
                byte = await reader.readexactly(1)
                if byte == b"\x00":
                    break
                host_bytes += byte
            host = host_bytes.decode("idna")
        else:
            host = str(ipaddress.IPv4Address(raw_ip))

        if command != 0x01:
            writer.write(b"\x00\x5b" + b"\x00" * 6)
            await writer.drain()
            return

        target = f"{host}:{port}"
        try:
            upstream_reader, upstream_writer = await _open_upstream_tunnel(
                self.upstream_host, self.upstream_port, target
            )
        except (ProxyError, OSError, asyncio.TimeoutError):
            writer.write(b"\x00\x5b" + b"\x00" * 6)
            await writer.drain()
            return

        writer.write(b"\x00\x5a" + b"\x00" * 6)
        await writer.drain()
        await _relay(reader, writer, upstream_reader, upstream_writer)


async def start_proxy_servers(
    upstream_host: str,
    upstream_port: int,
    listen_host: str,
    http_port: Optional[int],
    socks_port: Optional[int],
) -> List[asyncio.AbstractServer]:
    """Start the requested local proxy listeners and return the servers."""
    servers: List[asyncio.AbstractServer] = []
    if http_port:
        http_proxy = HttpProxy(upstream_host, upstream_port)
        servers.append(
            await asyncio.start_server(
                http_proxy.handle, listen_host, http_port, limit=MAX_HEADER + 1024
            )
        )
    if socks_port:
        socks_proxy = SocksProxy(upstream_host, upstream_port)
        servers.append(
            await asyncio.start_server(
                socks_proxy.handle, listen_host, socks_port, limit=MAX_HEADER + 1024
            )
        )
    if not servers:
        raise ValueError("at least one of http_port or socks_port must be set")
    return servers
