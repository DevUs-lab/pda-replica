"""One-button connection engine.

The tray application owns an instance of :class:`Session`. A session runs a
background thread that

1. finds the phone over adb,
2. installs or refreshes the Android companion when needed,
3. lets the phone app start sharing (restarting it when it is stuck),
4. forwards the phone proxy over USB and points the Windows proxy at it.

``start``/``stop`` are non-blocking; the state is reported through the
``on_state`` callback so the tray can update its icon.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import socket
import threading
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import __version__, systemproxy
from .proxy import start_proxy_servers
from .transport import (
    TransportError,
    add_forward,
    companion_version,
    find_adb,
    force_stop_companion,
    install_companion,
    launch_companion,
    list_devices,
    pick_device,
    probe_http_proxy,
    remove_forward,
)

LOG = logging.getLogger("linkbridge.session")

PHONE_PORT = 8000
LOCAL_PORT = 18000
HTTP_PORT = 8888
COMPANION_VERSION = "0.2.1"
HEALTH_INTERVAL = 15.0

ASSETS = Path(__file__).resolve().parent / "assets"
COMPANION_APK = ASSETS / "linkbridge-android.apk"

OFF = "off"
CONNECTING = "connecting"
ON = "on"
DISCONNECTING = "disconnecting"

StateCallback = Callable[[str, str], None]


def _pick_http_port(preferred: int) -> int:
    """Return ``preferred`` when it is free, otherwise a free port.

    Another LinkBridge (for example an older install) may still hold the
    default port. Binding elsewhere keeps the system proxy pointed at a
    working listener instead of a dead one.
    """
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                continue
            chosen = sock.getsockname()[1]
        if chosen != preferred:
            LOG.warning(
                "local proxy port %s is in use; using %s instead", preferred, chosen
            )
        return chosen
    raise TransportError("could not open a local proxy port")


class Session:
    """Connects the PC to the phone proxy and keeps it running."""

    def __init__(
        self,
        on_state: Optional[StateCallback] = None,
        http_port: int = HTTP_PORT,
        serial: Optional[str] = None,
    ) -> None:
        self._on_state = on_state
        self._http_port = http_port
        self._serial = serial
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop: Optional[asyncio.Event] = None

        self.state = OFF
        self.message = ""
        self.device = ""
        self.error = ""

    # ------------------------------------------------------------------ queries
    def status(self) -> Dict[str, str]:
        return {
            "state": self.state,
            "message": self.message,
            "device": self.device,
            "error": self.error,
            "version": __version__,
        }

    @property
    def is_on(self) -> bool:
        return self.state == ON

    @property
    def is_busy(self) -> bool:
        return self.state in (CONNECTING, DISCONNECTING)

    # ---------------------------------------------------------------- commands
    def start(self) -> None:
        if self.is_busy or self.is_on:
            return
        self.error = ""
        self._set(CONNECTING, "Connecting...")
        self._thread = threading.Thread(
            target=self._run, name="linkbridge-session", daemon=True
        )
        self._thread.start()

    def stop(self, wait: bool = False) -> None:
        loop, stop = self._loop, self._stop
        if loop is None or stop is None:
            return
        self._set(DISCONNECTING, "Disconnecting...")
        with contextlib.suppress(RuntimeError):
            loop.call_soon_threadsafe(stop.set)
        if wait and self._thread is not None:
            self._thread.join(timeout=30)

    def toggle(self, wait: bool = True) -> Dict[str, str]:
        if self.is_busy:
            return self.status()
        if self.is_on:
            self.stop(wait=wait)
        else:
            self.start()
            if wait:
                self.wait()
        return self.status()

    def wait(self, timeout: float = 60) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout=timeout)

    # ----------------------------------------------------------------- internals
    def _set(self, state: str, message: str) -> None:
        self.state = state
        self.message = message
        LOG.info("%s: %s", state, message)
        if self._on_state is not None:
            try:
                self._on_state(state, message)
            except Exception:  # pragma: no cover - a UI callback must never break us
                LOG.debug("state callback failed", exc_info=True)

    def _fail(self, message: str) -> None:
        self.error = message
        self._set(OFF, message)

    def _run(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._session())
        except TransportError as exc:
            self._fail(str(exc))
        except Exception as exc:  # noqa: BLE001 - reported to the user
            LOG.error("connection failed", exc_info=True)
            self._fail(f"Unexpected error: {exc}")
        finally:
            self._loop = None
            self._stop = None
            self._thread = None
            with contextlib.suppress(Exception):
                loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()

    async def _session(self) -> None:
        stop = asyncio.Event()
        self._stop = stop
        adb: Optional[str] = None
        serial: Optional[str] = None
        forwarded = False
        servers: List[asyncio.AbstractServer] = []
        snapshot: Optional[Dict[str, object]] = None
        failed = True

        try:
            adb = find_adb()
            device = await asyncio.to_thread(pick_device, list_devices(adb), self._serial)
            serial = device.serial
            self.device = device.model or device.serial
            self._set(CONNECTING, f"Phone found: {self.device}")

            await asyncio.to_thread(self._prepare_companion, adb, serial)

            await asyncio.to_thread(
                add_forward, adb, serial, LOCAL_PORT, f"tcp:{PHONE_PORT}"
            )
            forwarded = True

            # adb's forward accepts connections even while the phone port is
            # closed, so only a real CONNECT proves the proxy is usable.
            ready = await self._wait_until_proxy_ready(5.0)
            if not ready:
                self._set(CONNECTING, "Starting sharing on the phone...")
                await asyncio.to_thread(self._restart_companion, adb, serial)
                ready = await self._wait_until_proxy_ready(25.0)
            if not ready:
                raise TransportError(
                    "the phone app is running but the phone has no internet. "
                    "Open the VPN or mobile data on the phone and try again."
                )
            if stop.is_set():
                return

            http_port = _pick_http_port(self._http_port)
            servers = await start_proxy_servers(
                "127.0.0.1", LOCAL_PORT, "127.0.0.1", http_port, None
            )
            if systemproxy.supported():
                snapshot = systemproxy.enable(f"127.0.0.1:{http_port}")
            failed = False
            self._set(ON, f"Internet is active through {self.device}")

            await self._keep_alive(stop, adb, serial)
        finally:
            if snapshot is not None:
                systemproxy.restore(snapshot)
            for server in servers:
                server.close()
            for server in servers:
                with contextlib.suppress(Exception):
                    await server.wait_closed()
            if forwarded and adb is not None:
                await asyncio.to_thread(remove_forward, adb, serial, LOCAL_PORT)
                with contextlib.suppress(TransportError):
                    await asyncio.to_thread(launch_companion, adb, serial, "stop")
            if not failed:
                self._set(OFF, "Disconnected")

    async def _keep_alive(
        self, stop: "asyncio.Event", adb: str, serial: str
    ) -> None:
        """Watch the chain while connected and recover a stalled phone app.

        Without this the tray keeps saying "connected" while the phone side
        has stopped answering, and every program that uses the system proxy
        fails until the user toggles the icon by hand.
        """
        failures = 0
        while True:
            try:
                await asyncio.wait_for(stop.wait(), timeout=HEALTH_INTERVAL)
                return
            except TimeoutError:
                pass
            if await probe_http_proxy("127.0.0.1", LOCAL_PORT, timeout=8.0):
                failures = 0
                continue
            failures += 1
            if failures < 3:
                continue
            self._set(ON, "Reconnecting to the phone...")
            with contextlib.suppress(TransportError):
                await asyncio.to_thread(self._restart_companion, adb, serial)
            if await self._wait_until_proxy_ready(20.0):
                failures = 0
                self._set(ON, f"Internet is active through {self.device}")
                continue
            raise TransportError(
                "the phone stopped answering. Check the USB cable and the "
                "connection on the phone, then click the icon again."
            )

    @staticmethod
    async def _wait_until_proxy_ready(timeout: float) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            if await probe_http_proxy("127.0.0.1", LOCAL_PORT, timeout=6.0):
                return True
            if loop.time() >= deadline:
                return False
            await asyncio.sleep(0.4)

    @staticmethod
    def _prepare_companion(adb: str, serial: str) -> None:
        version = companion_version(adb, serial)
        if version == COMPANION_VERSION:
            return
        if not COMPANION_APK.is_file():
            if version:
                return
            raise TransportError(
                "the LinkBridge app is not installed on the phone and the bundled "
                "copy is missing. Install LinkBridge on the phone from the release page."
            )
        LOG.info("installing the Android companion %s (phone has %s)",
                 COMPANION_VERSION, version or "nothing")
        try:
            install_companion(adb, serial, COMPANION_APK)
        except TransportError as exc:
            if version:
                LOG.warning("could not update the phone app: %s", exc)
                return
            raise TransportError(
                "could not install the phone app automatically "
                f"({exc}). Install LinkBridge on the phone once from the release page."
            ) from exc

    @staticmethod
    def _restart_companion(adb: str, serial: str) -> None:
        with contextlib.suppress(TransportError):
            force_stop_companion(adb, serial)
        launch_companion(adb, serial, "start")
