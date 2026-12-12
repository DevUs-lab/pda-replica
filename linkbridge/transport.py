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
import sys
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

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


def _adb_filenames() -> Tuple[str, ...]:
    return ("adb.exe", "adb") if os.name == "nt" else ("adb", "adb.exe")


def _bundled_roots() -> List[str]:
    """Directories that may contain a bundled ``platform-tools`` folder.

    The Windows build ships ``platform-tools`` next to ``LinkBridge.exe`` so the
    user never installs adb. Source checkouts, installed packages, and
    PyInstaller's extraction directory are searched too.
    """
    roots: List[str] = []
    if getattr(sys, "frozen", False):
        roots.append(os.path.dirname(os.path.abspath(sys.executable)))
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(meipass)
    package_dir = os.path.dirname(os.path.abspath(__file__))
    roots.append(os.path.dirname(package_dir))
    roots.append(package_dir)
    roots.append(os.path.join(package_dir, "assets"))
    return roots


def find_adb() -> str:
    """Return the path to the adb executable, or raise TransportError.

    A bundled copy is preferred over ``PATH`` so a private platform-tools build
    is used when present. ``LINKBRIDGE_ADB`` and ``ADB`` override everything.
    """
    candidates: List[str] = []
    for env_name in ("LINKBRIDGE_ADB", "ADB"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(value)
    for root in _bundled_roots():
        for folder in (os.path.join(root, "platform-tools"), root):
            for name in _adb_filenames():
                candidates.append(os.path.join(folder, name))
    on_path = shutil.which("adb") or shutil.which("adb.exe")
    if on_path:
        candidates.append(on_path)

    seen = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if os.path.isfile(candidate):
            return candidate
    raise TransportError(
        "adb was not found. The Windows app ships its own platform-tools; if "
        "you are running from source, install Android platform-tools and make "
        "sure adb is on PATH."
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


KNOWN_STATES = {
    "device",
    "offline",
    "unauthorized",
    "recovery",
    "bootloader",
    "sideload",
    "connecting",
    "authorizing",
    "unknown",
    "host",
}


def list_devices(adb: Optional[str] = None) -> List[AdbDevice]:
    """List devices reported by ``adb devices -l``."""
    adb = adb or find_adb()
    output = _run_adb(adb, ["devices", "-l"])
    devices: List[AdbDevice] = []
    for line in output.splitlines()[1:]:
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        if state not in KNOWN_STATES:
            # Skip adb server chatter such as "daemon started successfully".
            continue
        model = ""
        for item in parts[2:]:
            if item.startswith("model:"):
                model = item.split(":", 1)[1].replace("_", " ")
        devices.append(AdbDevice(serial=serial, state=state, model=model))
    return devices


def pick_device(devices: Iterable[AdbDevice], serial: Optional[str] = None) -> AdbDevice:
    devices = list(devices)
    online = [device for device in devices if device.online]
    if serial:
        for device in online:
            if device.serial == serial:
                return device
        for device in devices:
            if device.serial == serial:
                raise TransportError(
                    f"device {serial!r} is {device.state}. Unlock the phone, "
                    "reconnect the cable, and try again."
                )
        raise TransportError(f"device {serial!r} is not connected")
    if not online:
        unauthorized = [d for d in devices if d.state == "unauthorized"]
        if unauthorized:
            raise TransportError(
                "the phone is connected but this computer is not authorized. "
                "Unlock the phone and tap Allow on the 'Allow USB debugging?' "
                "prompt (tick 'Always allow'), then try again."
            )
        offline = [d for d in devices if d.state == "offline"]
        if offline:
            raise TransportError(
                "the phone is connected but appears offline. Reconnect the USB "
                "cable, or stop other adb tools and try again."
            )
        raise TransportError(
            "no authorized USB device found. Enable USB debugging in the "
            "phone's Developer options, connect the cable, and confirm the "
            "authorization prompt."
        )
    if len(online) > 1:
        names = ", ".join(device.serial for device in online)
        raise TransportError(
            f"multiple USB devices are connected ({names}); choose one with --serial"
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
