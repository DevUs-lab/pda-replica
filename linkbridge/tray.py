"""Windows tray icon: the whole user interface is one icon.

Left click toggles the connection, right click opens a small menu. Everything
else (phone app, adb forward, Windows proxy) is handled by
:class:`linkbridge.session.Session`.

A second launch of the executable talks to the running instance over a
loopback control socket instead of starting a duplicate.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import socket
import subprocess
import sys
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Callable, Dict, Optional

from . import __product__, __version__, systemproxy
from .session import CONNECTING, DISCONNECTING, OFF, ON, Session

LOG = logging.getLogger("linkbridge.tray")

CONTROL_HOST = "127.0.0.1"
CONTROL_PORT = 47654

ASSETS = Path(__file__).resolve().parent / "assets"
ICON_FILE = ASSETS / "linkbridge.ico"

# Messages and flags used with the Win32 tray API.
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_NULL = 0x0000
WM_APP = 0x8000
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_TRAY = WM_APP + 1
WM_STATE = WM_APP + 2

NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x01, 0x02, 0x04, 0x10
NIIF_INFO, NIIF_WARNING = 0x01, 0x02
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
MF_STRING, MF_SEPARATOR, MF_GRAYED = 0x0000, 0x0800, 0x0001
SM_CXSMICON, SM_CYSMICON = 49, 50

ID_TOGGLE, ID_WINDOW, ID_QUIT = 1001, 1002, 1003


# --------------------------------------------------------------------- messages
def send_command(command: str, timeout: float = 120.0) -> Optional[Dict[str, object]]:
    """Send a command to the running tray, or return ``None``."""
    try:
        with socket.create_connection((CONTROL_HOST, CONTROL_PORT), timeout=3) as conn:
            conn.settimeout(timeout)
            conn.sendall((json.dumps({"command": command}) + "\n").encode("utf-8"))
            data = b""
            while not data.endswith(b"\n"):
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            return json.loads(data.decode("utf-8"))
    except (OSError, ValueError):
        return None


def activate() -> int:
    """Click replacement: toggle the running tray, or start it and connect."""
    if send_command("toggle") is not None:
        return 0
    return run_tray(connect_on_start=True)


def command(name: str) -> int:
    reply = send_command(name)
    if reply is None:
        print("LinkBridge is not running. Start it with: linkbridge tray",
              file=sys.stderr)
        return 1
    print(json.dumps(reply, indent=2))
    return 1 if reply.get("error") else 0


# ----------------------------------------------------------------- win32 structs
if os.name == "nt":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    LRESULT = ctypes.c_ssize_t
    WNDPROC = ctypes.WINFUNCTYPE(
        LRESULT, wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t
    )

    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
            ("guidItem", GUID),
            ("hBalloonIcon", wintypes.HICON),
        ]

    class WNDCLASSEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.UINT),
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HBRUSH),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
            ("hIconSm", wintypes.HICON),
        ]

    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = (
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
    )
    user32.DefWindowProcW.restype = LRESULT
    user32.DefWindowProcW.argtypes = (
        wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
    )
    user32.RegisterClassExW.restype = wintypes.WORD
    user32.RegisterClassExW.argtypes = (ctypes.POINTER(WNDCLASSEXW),)
    user32.GetMessageW.restype = ctypes.c_int
    user32.GetMessageW.argtypes = (
        ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
    )
    user32.DispatchMessageW.restype = LRESULT
    user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = (ctypes.POINTER(wintypes.MSG),)
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = (
        wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    )
    user32.LoadIconW.restype = wintypes.HANDLE
    user32.LoadIconW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR)
    user32.AppendMenuW.restype = wintypes.BOOL
    user32.AppendMenuW.argtypes = (
        wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR,
    )
    user32.CreatePopupMenu.restype = wintypes.HMENU
    user32.DestroyMenu.restype = wintypes.BOOL
    user32.DestroyMenu.argtypes = (wintypes.HMENU,)
    user32.TrackPopupMenu.restype = wintypes.UINT
    user32.TrackPopupMenu.argtypes = (
        wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, wintypes.HWND, wintypes.LPVOID,
    )
    user32.PostMessageW.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = (
        wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t,
    )
    user32.DestroyWindow.restype = wintypes.BOOL
    user32.DestroyWindow.argtypes = (wintypes.HWND,)
    user32.DefWindowProcW.restype = LRESULT
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
    user32.PostQuitMessage.restype = None
    user32.PostQuitMessage.argtypes = (ctypes.c_int,)
    user32.RegisterWindowMessageW.restype = wintypes.UINT
    user32.RegisterWindowMessageW.argtypes = (wintypes.LPCWSTR,)
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL
    shell32.Shell_NotifyIconW.argtypes = (
        wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW),
    )
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE
    kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)


# ----------------------------------------------------------------- control socket
class ControlServer(threading.Thread):
    """Accept ``toggle``/``status``/``quit`` requests from other processes."""

    def __init__(self, handler: Callable[[str], Dict[str, object]]) -> None:
        super().__init__(name="linkbridge-control", daemon=True)
        self._handler = handler
        self._stop = threading.Event()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.bind((CONTROL_HOST, CONTROL_PORT))
        self._socket.listen(4)
        self._socket.settimeout(1.0)

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._socket.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(120)
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        data += chunk
                    request = json.loads(data.decode("utf-8") or "{}")
                    reply = self._handler(str(request.get("command", "status")))
                except Exception as exc:  # noqa: BLE001 - reply to the caller
                    LOG.debug("control command failed", exc_info=True)
                    reply = {"error": str(exc)}
                try:
                    conn.sendall((json.dumps(reply) + "\n").encode("utf-8"))
                except OSError:
                    pass

    def stop(self) -> None:
        self._stop.set()
        try:
            self._socket.close()
        except OSError:
            pass


# ------------------------------------------------------------------------- tray
class Tray:
    def __init__(self, connect_on_start: bool = False) -> None:
        self._pending: Optional[tuple] = None
        self._lock = threading.Lock()
        self._previous = OFF
        self._hwnd = None
        self._icon = None
        self._nid = None
        self._wndproc = WNDPROC(self._on_message)
        self._class_name = "LinkBridgeTrayWindow"
        self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

        self.session = Session(on_state=self._on_state)
        # Raises OSError when another instance already owns the port.
        self._control = ControlServer(self._handle_command)

        self._create_window()
        self._add_icon()
        self._control.start()
        if systemproxy.supported():
            systemproxy.repair()

        self._refresh()
        if connect_on_start:
            self.session.start()

    # ------------------------------------------------------------------- window
    def _create_window(self) -> None:
        instance = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = self._wndproc
        wc.hInstance = instance
        wc.lpszClassName = self._class_name
        if not user32.RegisterClassExW(ctypes.byref(wc)):
            error = ctypes.get_last_error()
            if error not in (0, 1410):  # 1410: class already registered
                raise OSError(error, "RegisterClassExW failed")
        self._hwnd = user32.CreateWindowExW(
            0, self._class_name, __product__, 0, 0, 0, 0, 0, None, None, instance, None
        )
        if not self._hwnd:
            raise OSError(ctypes.get_last_error(), "CreateWindowExW failed")

    def _load_icon(self):
        size = user32.GetSystemMetrics(SM_CXSMICON) or 16
        if ICON_FILE.is_file():
            handle = user32.LoadImageW(
                None, str(ICON_FILE), IMAGE_ICON, size, size, LR_LOADFROMFILE
            )
            if handle:
                return handle
        return user32.LoadIconW(None, ctypes.cast(32512, wintypes.LPCWSTR))

    def _add_icon(self) -> None:
        self._icon = self._load_icon()
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self._icon
        nid.szTip = f"{__product__} {__version__}"
        if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
            LOG.warning("could not add the notification area icon")
        self._nid = nid

    # -------------------------------------------------------------------- state
    def _on_state(self, state: str, message: str) -> None:
        with self._lock:
            self._pending = (state, message)
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_STATE, 0, 0)

    def _tooltip(self) -> str:
        session = self.session
        if session.state == ON:
            return f"{__product__}: internet through {session.device or 'phone'}"
        if session.state == CONNECTING:
            return f"{__product__}: connecting..."
        if session.state == DISCONNECTING:
            return f"{__product__}: disconnecting..."
        return f"{__product__}: off (click to connect)"

    def _refresh(self) -> None:
        if self._nid is None:
            return
        self._nid.szTip = self._tooltip()[:127]
        self._nid.uFlags = NIF_TIP
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def _balloon(self, title: str, message: str, warning: bool = False) -> None:
        if self._nid is None:
            return
        self._nid.uFlags = NIF_INFO
        self._nid.szInfoTitle = title[:63]
        self._nid.szInfo = message[:255]
        self._nid.dwInfoFlags = NIIF_WARNING if warning else NIIF_INFO
        shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid))

    def _apply_pending(self) -> None:
        with self._lock:
            pending, self._pending = self._pending, None
        if pending is None:
            return
        state, message = pending
        previous, self._previous = self._previous, state
        self._refresh()
        if state == ON:
            self._balloon("Connected", message)
        elif state == OFF and self.session.error:
            self._balloon("Connection failed", self.session.error, warning=True)
        elif state == OFF and previous == DISCONNECTING:
            self._balloon("Disconnected", "Windows proxy settings were restored.")

    # ------------------------------------------------------------------ actions
    def _toggle(self) -> None:
        if self.session.is_busy:
            return
        if self.session.is_on:
            self.session.stop()
        else:
            self.session.start()

    def _open_window(self) -> None:
        if getattr(sys, "frozen", False):
            command = [sys.executable, "gui"]
        else:
            command = [sys.executable, "-m", "linkbridge", "gui"]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            subprocess.Popen(command, creationflags=flags, close_fds=True)
        except OSError:
            LOG.warning("could not open the window", exc_info=True)

    def _quit(self) -> None:
        self.session.stop(wait=True)
        user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)

    def _show_menu(self) -> None:
        menu = user32.CreatePopupMenu()
        busy = self.session.is_busy
        if self.session.is_on:
            label = "Disconnect"
        elif busy:
            label = "Connecting..."
        else:
            label = "Connect"
        user32.AppendMenuW(menu, MF_STRING | (MF_GRAYED if busy else 0), ID_TOGGLE, label)
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_WINDOW, "Open LinkBridge window")
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "Quit")
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(self._hwnd)
        choice = user32.TrackPopupMenu(
            menu,
            TPM_RIGHTBUTTON | TPM_RETURNCMD,
            point.x, point.y, 0, self._hwnd, None,
        )
        user32.PostMessageW(self._hwnd, WM_NULL, 0, 0)
        user32.DestroyMenu(menu)
        if choice == ID_TOGGLE:
            self._toggle()
        elif choice == ID_WINDOW:
            self._open_window()
        elif choice == ID_QUIT:
            self._quit()

    def _handle_command(self, name: str) -> Dict[str, object]:
        if name == "toggle":
            return self.session.toggle(wait=True)
        if name == "status":
            return self.session.status()
        if name == "quit":
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
            return {"state": "off", "message": "quitting"}
        return {"error": f"unknown command {name!r}"}

    # -------------------------------------------------------------------- events
    def _on_message(self, hwnd, msg, wparam, lparam):
        if msg == WM_TRAY:
            event = lparam & 0xFFFF
            if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                self._toggle()
            elif event == WM_RBUTTONUP:
                self._show_menu()
            return 0
        if msg == WM_STATE:
            self._apply_pending()
            return 0
        if msg == WM_CLOSE:
            self.session.stop(wait=True)
            user32.DestroyWindow(hwnd)
            return 0
        if msg == WM_DESTROY:
            if self._nid is not None:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid))
                self._nid = None
            self._control.stop()
            user32.PostQuitMessage(0)
            return 0
        if msg == self._taskbar_created:
            # Explorer restarted: put the icon back.
            self._nid = None
            self._add_icon()
            self._refresh()
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self) -> None:
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))


def run_tray(connect_on_start: bool = False) -> int:
    if os.name != "nt":
        print(
            "The tray icon is Windows only. Use 'linkbridge gui' or "
            "'linkbridge run --usb' instead.",
            file=sys.stderr,
        )
        return 1
    try:
        tray = Tray(connect_on_start)
    except OSError as exc:
        # Another instance owns the control port; make it toggle instead.
        if send_command("toggle") is not None:
            return 0
        print(f"could not start the tray icon: {exc}", file=sys.stderr)
        return 1
    tray.run()
    return 0
