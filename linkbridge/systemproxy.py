"""Point the operating system's HTTP proxy at LinkBridge.

On Windows, programs that use WinINET (Edge, Chrome, the Microsoft Store,
PowerShell) read the proxy from the current user's Internet Settings. When a
LinkBridge session starts we set those values to the local HTTP proxy and put
the previous values back when the session stops, so the user does not have to
configure a proxy by hand.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import tempfile
from pathlib import Path
from typing import Dict, Optional

LOG = logging.getLogger("linkbridge.systemproxy")

SETTINGS_KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
FIELDS = ("ProxyEnable", "ProxyServer", "ProxyOverride", "AutoConfigURL")
DEFAULT_BYPASS = "<local>"

INTERNET_OPTION_REFRESH = 37
INTERNET_OPTION_SETTINGS_CHANGED = 39

LOCAL_PREFIX = "127.0.0.1:"


def supported() -> bool:
    """True when LinkBridge can route system traffic through its proxy."""
    return os.name == "nt"


def _read() -> Dict[str, object]:
    import winreg

    values: Dict[str, object] = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SETTINGS_KEY) as key:
        for name in FIELDS:
            try:
                values[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                values[name] = None
    return values


def _write(name: str, value: object) -> None:
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, SETTINGS_KEY, 0, winreg.KEY_SET_VALUE
    ) as key:
        if value is None:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass
            return
        kind = winreg.REG_DWORD if name == "ProxyEnable" else winreg.REG_SZ
        winreg.SetValueEx(key, name, 0, kind, value)


def _notify() -> None:
    """Tell running programs that the proxy settings changed."""
    try:
        import ctypes

        wininet = ctypes.windll.wininet
        wininet.InternetSetOptionW(None, INTERNET_OPTION_SETTINGS_CHANGED, None, 0)
        wininet.InternetSetOptionW(None, INTERNET_OPTION_REFRESH, None, 0)
    except Exception:  # pragma: no cover - non-Windows or restricted shell
        LOG.debug("could not notify WinINET about the proxy change", exc_info=True)


def _backup_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    return Path(base) / "LinkBridge" / "proxy-backup.json"


def _save_backup(values: Dict[str, object]) -> None:
    """Keep the previous settings on disk in case the app is killed."""
    try:
        path = _backup_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values), encoding="utf-8")
    except OSError:
        LOG.debug("could not save the proxy backup", exc_info=True)


def _clear_backup() -> None:
    try:
        _backup_path().unlink()
    except OSError:
        pass


def enable(
    server: str, bypass: str = DEFAULT_BYPASS
) -> Optional[Dict[str, object]]:
    """Route system traffic through ``server`` and return the previous settings.

    Returns ``None`` when the platform has no settings to change.
    """
    if not supported():
        return None
    previous = _read()
    _save_backup(previous)
    # A PAC script takes precedence over ProxyServer, so clear it for the
    # duration of the session; ``restore`` puts it back.
    _write("AutoConfigURL", None)
    _write("ProxyServer", server)
    _write("ProxyOverride", bypass)
    _write("ProxyEnable", 1)
    _notify()
    return previous


def restore(previous: Optional[Dict[str, object]]) -> None:
    """Put back the settings captured by :func:`enable`."""
    if previous is None or not supported():
        return
    for name in FIELDS:
        _write(name, previous.get(name))
    _notify()
    _clear_backup()


def repair() -> bool:
    """Undo a session that was killed before it could restore the proxy."""
    if not supported():
        return False
    try:
        data = json.loads(_backup_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict):
        data = None
    current = str(_read().get("ProxyServer") or "")
    if not current.startswith(LOCAL_PREFIX):
        if data is not None:
            # The user or another program set the proxy since; leave it alone.
            _clear_backup()
        return False
    if _local_proxy_alive(current):
        # Something is still listening there; it may be another instance.
        return False
    if data is not None:
        for name in FIELDS:
            _write(name, data.get(name))
    else:
        _write("ProxyEnable", 0)
        _write("ProxyServer", None)
    _notify()
    _clear_backup()
    LOG.info("cleared a proxy setting that pointed at a stopped proxy")
    return True


def _local_proxy_alive(server: str) -> bool:
    host, _, port = server.partition(":")
    try:
        with socket.create_connection((host, int(port)), timeout=1.5):
            return True
    except (OSError, ValueError):
        return False


def current() -> Optional[str]:
    """Return the proxy server Windows is using, or ``None``."""
    if not supported():
        return None
    values = _read()
    if values.get("ProxyEnable"):
        return str(values.get("ProxyServer") or "")
    return None
