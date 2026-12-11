"""Device discovery and transport setup for the phone tethering proxy.

Two transports are supported:

* USB  -- ``adb forward`` makes the phone's proxy reachable on localhost.
* Wi-Fi -- the phone's hotspot address is used directly.

Neither transport needs a special handshake: the compatible phone app speaks
a plain HTTP proxy (including ``CONNECT``) and SOCKS4/SOCKS5 on port 8000.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

DEFAULT_PROXY_PORT = 8000
FALLBACK_PROXY_PORT = 8001

COMPANION_PACKAGE = "com.devuspk.linkbridge"
COMPANION_ACTIVITY = f"{COMPANION_PACKAGE}/.AutoStartActivity"
COMPANION_EXTRA = "com.devuspk.linkbridge.EXTRA_ACTION"


class TransportError(RuntimeError):
    """Raised when adb or the phone proxy cannot be reached."""


@dataclass(frozen=True)
class AdbDevice:
    serial: str
    state: str
    model: str = ""

    @property
    def online(self) -> bool:
        return self.state == "device"


def find_adb() -> str:
    """Return the path to the adb executable, or raise TransportError."""
    candidates = [
        os.environ.get("ADB"),
        shutil.which("adb"),
        shutil.which("adb.exe"),
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    raise TransportError(
        "adb was not found. Install Android platform-tools and make sure adb is on PATH."
    )


def _run_adb(adb: str, args: Sequence[str]) -> str:
    options = {}
    if os.name == "nt":
        # Avoid a console window flashing in the GUI build.
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            [adb, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=20,
            check=False,
            **options,
        )
    except OSError as exc:  # pragma: no cover - platform dependent
        raise TransportError(f"failed to run adb: {exc}") from exc
    except subprocess.TimeoutExpired as exc:  # pragma: no cover
        raise TransportError("adb timed out") from exc
    if completed.returncode != 0:
        output = (completed.stdout or "").strip()
        raise TransportError(output or f"adb exited with {completed.returncode}")
    return completed.stdout or ""


def list_devices(adb: Optional[str] = None) -> List[AdbDevice]:
    """List devices reported by ``adb devices -l``."""
    adb = adb or find_adb()
    output = _run_adb(adb, ["devices", "-l"])
    devices: List[AdbDevice] = []
    for line in output.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for item in parts[2:]:
            if item.startswith("model:"):
                model = item.split(":", 1)[1].replace("_", " ")
        devices.append(AdbDevice(serial=serial, state=state, model=model))
    return devices


def pick_device(devices: Iterable[AdbDevice], serial: Optional[str] = None) -> AdbDevice:
    online = [device for device in devices if device.online]
    if serial:
        for device in online:
            if device.serial == serial:
                return device
        raise TransportError(f"device {serial!r} is not connected")
    if not online:
        raise TransportError(
            "no authorized adb device found. Enable USB debugging, connect the "
            "phone, and confirm the authorization prompt."
        )
    if len(online) > 1:
        names = ", ".join(device.serial for device in online)
        raise TransportError(
            f"multiple adb devices are connected ({names}); choose one with --serial"
        )
    return online[0]


def add_forward(adb: str, serial: Optional[str], local_port: int, remote: str) -> None:
    """Create an adb forward from ``localhost:local_port`` to ``remote``."""
    args = ["-s", serial] if serial else []
    args += ["forward", f"tcp:{local_port}", remote]
    _run_adb(adb, args)


def remove_forward(adb: str, serial: Optional[str], local_port: int) -> None:
    args = ["-s", serial] if serial else []
    args += ["forward", "--remove", f"tcp:{local_port}"]
    try:
        _run_adb(adb, args)
    except TransportError:
        pass


def _device_args(serial: Optional[str]) -> List[str]:
    return ["-s", serial] if serial else []


def companion_version(adb: str, serial: Optional[str]) -> Optional[str]:
    """Return the version name of the installed companion, or ``None``."""
    try:
        output = _run_adb(
            adb, _device_args(serial) + ["shell", "dumpsys", "package", COMPANION_PACKAGE]
        )
    except TransportError:
        return None
    match = re.search(r"versionName=(\S+)", output)
    return match.group(1) if match else None


def install_companion(adb: str, serial: Optional[str], apk: "os.PathLike[str]") -> None:
    """Install or upgrade the companion APK on the phone."""
    _run_adb(adb, _device_args(serial) + ["install", "-r", "-g", str(apk)])


def launch_companion(adb: str, serial: Optional[str], action: str = "start") -> None:
    """Start or stop sharing on the phone without the user touching it."""
    _run_adb(
        adb,
        _device_args(serial)
        + [
            "shell",
            "am",
            "start",
            "-n",
            COMPANION_ACTIVITY,
            "--es",
            COMPANION_EXTRA,
            action,
        ],
    )


def force_stop_companion(adb: str, serial: Optional[str]) -> None:
    _run_adb(
        adb,
        _device_args(serial) + ["shell", "am", "force-stop", COMPANION_PACKAGE],
    )


async def tcp_open(host: str, port: int, timeout: float = 5.0) -> bool:
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
    except (OSError, asyncio.TimeoutError):
        return False
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass
    return True


async def wait_for_proxy(host: str, port: int, timeout: float = 15.0) -> None:
    """Wait until the phone proxy accepts TCP connections."""
    deadline = asyncio.get_running_loop().time() + timeout
    while asyncio.get_running_loop().time() < deadline:
        if await tcp_open(host, port, timeout=2.0):
            return
        await asyncio.sleep(0.4)
    raise TransportError(
        f"could not reach the phone tethering proxy at {host}:{port}. "
        "Start USB/Wi-Fi tethering in the phone's companion app and try again."
    )


async def probe_http_proxy(host: str, port: int, timeout: float = 8.0) -> bool:
    """Check that ``host:port`` behaves like the phone's HTTP proxy.

    A ``CONNECT`` request is issued against a well-known host. A real proxy
    replies with a status line even when the upstream network is unavailable.
    """
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=timeout
        )
    except (OSError, asyncio.TimeoutError):
        return False
    try:
        writer.write(
            b"CONNECT example.com:443 HTTP/1.1\r\n"
            b"Host: example.com:443\r\n"
            b"Proxy-Connection: close\r\n\r\n"
        )
        await writer.drain()
        data = await asyncio.wait_for(reader.read(64), timeout=timeout)
        return data.startswith(b"HTTP/") and b" 200 " in data
    except (OSError, asyncio.TimeoutError):
        return False
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
