"""Command line entry point for LinkBridge."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import sys
from typing import List, Optional

from . import __version__
from . import systemproxy
from .proxy import start_proxy_servers
from .transport import (
    DEFAULT_PROXY_PORT,
    TransportError,
    add_forward,
    find_adb,
    list_devices,
    pick_device,
    probe_http_proxy,
    remove_forward,
    tcp_open,
    wait_for_proxy,
)

LOG = logging.getLogger("linkbridge")

DEFAULT_HTTP_PORT = 8888
DEFAULT_SOCKS_PORT = 1080
DEFAULT_LOCAL_PORT = 18000


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linkbridge",
        description="LinkBridge - share your phone's internet with your computer.",
    )
    parser.add_argument(
        "--version", action="version", version=f"LinkBridge {__version__}"
    )
    parser.add_argument(
        "-v", "--verbose", action="store_true", help="enable debug logging"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("gui", help="open the graphical application")

    tray = subparsers.add_parser(
        "tray", help="run the Windows tray icon (one click to connect)"
    )
    tray.add_argument(
        "--no-connect",
        action="store_true",
        help="start the icon without connecting",
    )
    subparsers.add_parser(
        "activate", help="connect or disconnect through the tray icon"
    )
    for name, summary in (
        ("toggle", "toggle the running tray icon"),
        ("status", "print the tray icon status"),
        ("quit", "close the running tray icon"),
    ):
        subparsers.add_parser(name, help=summary)

    subparsers.add_parser("devices", help="list adb devices")

    probe = subparsers.add_parser(
        "probe", help="check that the phone's tethering proxy is reachable"
    )
    probe.add_argument("--host", required=True, help="phone IP or 127.0.0.1")
    probe.add_argument("--port", type=int, default=DEFAULT_PROXY_PORT)

    run = subparsers.add_parser(
        "run", help="start local HTTP/SOCKS proxies through the phone"
    )
    transport = run.add_mutually_exclusive_group()
    transport.add_argument(
        "--usb",
        action="store_true",
        help="use adb USB forwarding (default when --host is omitted)",
    )
    transport.add_argument(
        "--host", help="phone IP for Wi-Fi/hotspot mode (e.g. 192.168.49.1)"
    )
    run.add_argument(
        "--port", type=int, default=DEFAULT_PROXY_PORT, help="phone proxy port"
    )
    run.add_argument("--serial", help="adb device serial to use")
    run.add_argument(
        "--local-port",
        type=int,
        default=DEFAULT_LOCAL_PORT,
        help="local port for the adb forward (USB mode)",
    )
    run.add_argument(
        "--remote",
        default=None,
        help="adb forward target (default: tcp:<port>)",
    )
    run.add_argument(
        "--listen", default="127.0.0.1", help="address for local proxy listeners"
    )
    run.add_argument(
        "--http-port",
        type=int,
        default=DEFAULT_HTTP_PORT,
        help="local HTTP proxy port (0 disables)",
    )
    run.add_argument(
        "--socks-port",
        type=int,
        default=DEFAULT_SOCKS_PORT,
        help="local SOCKS proxy port (0 disables)",
    )
    run.add_argument(
        "--system-proxy",
        action="store_true",
        help="set the Windows system proxy to the local HTTP proxy while running",
    )
    run.add_argument(
        "--upstream",
        help="override upstream proxy as HOST:PORT (skips adb/wifi setup)",
    )
    run.add_argument(
        "--wait",
        type=float,
        default=15.0,
        help="seconds to wait for the phone proxy (default: 15)",
    )
    return parser


def _print_devices() -> int:
    adb = find_adb()
    devices = list_devices(adb)
    if not devices:
        print("No adb devices found.")
        print("Enable USB debugging on the phone and reconnect the cable.")
        return 1
    print(f"{'SERIAL':<24} {'STATE':<10} MODEL")
    for device in devices:
        print(f"{device.serial:<24} {device.state:<10} {device.model}")
    return 0


async def _probe(host: str, port: int) -> int:
    if not await tcp_open(host, port):
        print(f"FAIL  {host}:{port} is not reachable")
        return 1
    print(f"OK    {host}:{port} accepts TCP connections")
    if await probe_http_proxy(host, port):
        print(f"OK    {host}:{port} answered a CONNECT request (HTTP proxy)")
        return 0
    print(
        f"WARN  {host}:{port} is open but did not answer CONNECT; "
        "start tethering in the phone's companion app and try again."
    )
    return 2


def _parse_upstream(value: str) -> tuple:
    from .proxy import split_host_port

    return split_host_port(value, default_port=DEFAULT_PROXY_PORT)


async def _run(args: argparse.Namespace) -> int:
    adb: Optional[str] = None
    serial: Optional[str] = None
    forwarded = False
    proxy_snapshot: Optional[dict] = None

    try:
        if args.upstream:
            host, port = _parse_upstream(args.upstream)
            print(f"Using upstream proxy {host}:{port}")
        elif args.host:
            host, port = args.host, args.port
            print(f"Using Wi-Fi proxy {host}:{port}")
            await wait_for_proxy(host, port, timeout=args.wait)
        else:
            adb = find_adb()
            device = pick_device(list_devices(adb), args.serial)
            serial = device.serial
            remote = args.remote or f"tcp:{args.port}"
            add_forward(adb, serial, args.local_port, remote)
            forwarded = True
            host, port = "127.0.0.1", args.local_port
            print(f"adb device {serial}: tcp:{args.local_port} -> {remote}")
            await wait_for_proxy(host, port, timeout=args.wait)

        http_port = args.http_port or None
        socks_port = args.socks_port or None
        servers = await start_proxy_servers(
            host, port, args.listen, http_port, socks_port
        )
        if args.system_proxy and http_port and systemproxy.supported():
            proxy_snapshot = systemproxy.enable(f"127.0.0.1:{http_port}")
            print(f"System proxy   : 127.0.0.1:{http_port}")

        print()
        print(f"Phone proxy   : {host}:{port}")
        if http_port:
            print(f"HTTP proxy    : http://{args.listen}:{http_port}")
        if socks_port:
            print(f"SOCKS proxy   : socks5h://{args.listen}:{socks_port}")
        print()
        print("Try it in this shell:")
        if http_port:
            print(f"  export http_proxy=http://{args.listen}:{http_port}")
            print(f"  export https_proxy=http://{args.listen}:{http_port}")
        if socks_port:
            print(f"  export all_proxy=socks5h://{args.listen}:{socks_port}")
        print("  curl https://ifconfig.me")
        print()
        print("Press Ctrl+C to stop.")

        try:
            await asyncio.Event().wait()
        finally:
            for server in servers:
                server.close()
            for server in servers:
                with contextlib.suppress(Exception):
                    await server.wait_closed()
    finally:
        if proxy_snapshot is not None:
            systemproxy.restore(proxy_snapshot)
        if forwarded and adb is not None:
            remove_forward(adb, serial, args.local_port)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(message)s",
    )

    try:
        if args.command == "gui":
            from .gui import run_gui

            return run_gui()
        if args.command == "tray":
            from .tray import run_tray

            return run_tray(connect_on_start=not args.no_connect)
        if args.command == "activate":
            from .tray import activate

            return activate()
        if args.command in ("toggle", "status", "quit"):
            from .tray import command

            return command(args.command)
        if args.command == "devices":
            return _print_devices()
        if args.command == "probe":
            return asyncio.run(_probe(args.host, args.port))
        if args.command == "run":
            return asyncio.run(_run(args))
    except TransportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped")
        return 0
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
