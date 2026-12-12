"""Tkinter desktop application for LinkBridge.

The GUI is deliberately small: choose USB or Wi-Fi, press Connect, and the app
starts the local HTTP/SOCKS proxies in a background thread. It requires only
the Python standard library plus Tk (``python3-tk`` on Debian/Ubuntu).
"""

from __future__ import annotations

import asyncio
import logging
import os
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from typing import Dict, List, Optional, Tuple

from . import (
    __developer__,
    __product__,
    __publisher__,
    __support_email__,
    __version__,
)
from . import systemproxy
from .proxy import start_proxy_servers
from .transport import (
    DEFAULT_PROXY_PORT,
    AdbDevice,
    TransportError,
    add_forward,
    find_adb,
    list_devices,
    pick_device,
    remove_forward,
    wait_for_proxy,
)

LOG = logging.getLogger("linkbridge.gui")

ASSETS = Path(__file__).resolve().parent / "assets"

DEFAULT_HTTP_PORT = 8888
DEFAULT_SOCKS_PORT = 1080
DEFAULT_LOCAL_PORT = 18000
DEFAULT_WIFI_HOST = "192.168.49.1"


class QueueLogHandler(logging.Handler):
    """Send log records to the Tk event queue."""

    def __init__(self, events: "queue.Queue[Tuple[str, object]]") -> None:
        super().__init__()
        self.events = events
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.events.put_nowait(("log", record.levelname, self.format(record)))
        except Exception:
            pass


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.events: "queue.Queue[Tuple[str, object]]" = queue.Queue()
        self.worker: Optional[threading.Thread] = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self.stop_event: Optional[asyncio.Event] = None
        self.devices: List[AdbDevice] = []

        self.mode_var = tk.StringVar(value="usb")
        self.device_var = tk.StringVar()
        self.host_var = tk.StringVar(value=DEFAULT_WIFI_HOST)
        self.phone_port_var = tk.StringVar(value=str(DEFAULT_PROXY_PORT))
        self.http_port_var = tk.StringVar(value=str(DEFAULT_HTTP_PORT))
        self.socks_port_var = tk.StringVar(value=str(DEFAULT_SOCKS_PORT))
        self.status_var = tk.StringVar(value="Ready")
        self.running_var = tk.StringVar(value="Not connected")

        self._set_windows_app_id()
        self._configure_logging()
        self._build_ui()
        self._sync_mode()
        self.root.after(100, self._drain_events)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.refresh_devices()

    # ------------------------------------------------------------------ logging
    @staticmethod
    def _set_windows_app_id() -> None:
        """Group the taskbar icon correctly on Windows."""
        if os.name != "nt":
            return
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "DevUsPK.LinkBridge"
            )
        except Exception:
            pass

    def _configure_logging(self) -> None:
        logger = logging.getLogger("linkbridge")
        logger.setLevel(logging.INFO)
        handler = QueueLogHandler(self.events)
        logger.addHandler(handler)
        self._log_handler = handler

    # ----------------------------------------------------------------------- ui
    def _build_ui(self) -> None:
        self.root.title(__product__)
        self.root.minsize(580, 560)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(3, weight=1)
        self._load_window_icon()

        menubar = tk.Menu(self.root)
        help_menu = tk.Menu(menubar, tearoff=False)
        help_menu.add_command(label=f"About {__product__}", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        self.root.config(menu=menubar)

        header = ttk.Frame(self.root, padding=(16, 14, 16, 6))
        header.grid(row=0, column=0, sticky="ew")
        title_box = ttk.Frame(header)
        title_box.pack(side="left")
        ttk.Label(
            title_box, text=__product__, font=("TkDefaultFont", 18, "bold")
        ).pack(anchor="w")
        ttk.Label(
            title_box,
            text="Connect your phone. Share your internet.",
            foreground="#666",
        ).pack(anchor="w")
        ttk.Label(header, text=f"v{__version__}", foreground="#666").pack(
            side="right", anchor="n"
        )

        body = ttk.Frame(self.root, padding=(16, 4, 16, 4))
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(1, weight=1)

        ttk.Label(body, text="Connection").grid(row=0, column=0, sticky="w")
        modes = ttk.Frame(body)
        modes.grid(row=0, column=1, sticky="w")
        ttk.Radiobutton(
            modes, text="USB (adb)", value="usb", variable=self.mode_var,
            command=self._sync_mode,
        ).pack(side="left")
        ttk.Radiobutton(
            modes, text="Wi-Fi / hotspot", value="wifi", variable=self.mode_var,
            command=self._sync_mode,
        ).pack(side="left", padx=(16, 0))

        self.usb_frame = ttk.LabelFrame(body, text="USB device", padding=10)
        self.usb_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.usb_frame.columnconfigure(0, weight=1)
        self.device_combo = ttk.Combobox(
            self.usb_frame, textvariable=self.device_var, state="readonly"
        )
        self.device_combo.grid(row=0, column=0, sticky="ew")
        self.refresh_button = ttk.Button(
            self.usb_frame, text="Refresh", command=self.refresh_devices
        )
        self.refresh_button.grid(row=0, column=1, padx=(8, 0))

        self.wifi_frame = ttk.LabelFrame(body, text="Wi-Fi phone address", padding=10)
        self.wifi_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.wifi_frame.columnconfigure(1, weight=1)
        ttk.Label(self.wifi_frame, text="Phone IP").grid(row=0, column=0, sticky="w")
        self.host_entry = ttk.Entry(self.wifi_frame, textvariable=self.host_var)
        self.host_entry.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        ttk.Label(
            self.wifi_frame,
            text="Usually 192.168.49.1 for a phone hotspot or Wi-Fi Direct.",
            foreground="#666",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        ports = ttk.LabelFrame(body, text="Local proxies", padding=10)
        ports.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        ttk.Label(ports, text="HTTP port").grid(row=0, column=0, sticky="w")
        ttk.Entry(ports, textvariable=self.http_port_var, width=8).grid(
            row=0, column=1, sticky="w", padx=(8, 16)
        )
        ttk.Label(ports, text="SOCKS port").grid(row=0, column=2, sticky="w")
        ttk.Entry(ports, textvariable=self.socks_port_var, width=8).grid(
            row=0, column=3, sticky="w", padx=(8, 16)
        )
        ttk.Label(ports, text="Phone port").grid(row=0, column=4, sticky="w")
        ttk.Entry(ports, textvariable=self.phone_port_var, width=8).grid(
            row=0, column=5, sticky="w", padx=(8, 0)
        )

        actions = ttk.Frame(self.root, padding=(16, 8, 16, 4))
        actions.grid(row=2, column=0, sticky="ew")
        actions.columnconfigure(2, weight=1)
        self.connect_button = ttk.Button(
            actions, text="Connect", command=self.connect, style="Accent.TButton"
        )
        self.connect_button.grid(row=0, column=0)
        self.disconnect_button = ttk.Button(
            actions, text="Disconnect", command=self.disconnect, state="disabled"
        )
        self.disconnect_button.grid(row=0, column=1, padx=(8, 0))
        self.copy_button = ttk.Button(
            actions, text="Copy proxy settings", command=self.copy_settings,
            state="disabled",
        )
        self.copy_button.grid(row=0, column=3, sticky="e")

        status = ttk.Frame(self.root, padding=(16, 4, 16, 4))
        status.grid(row=4, column=0, sticky="ew")
        status.columnconfigure(0, weight=1)
        ttk.Label(status, textvariable=self.running_var, foreground="#0a6").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(status, textvariable=self.status_var, foreground="#666").grid(
            row=1, column=0, sticky="w"
        )

        log_frame = ttk.LabelFrame(self.root, text="Log", padding=(8, 6))
        log_frame.grid(row=3, column=0, sticky="nsew", padx=16, pady=(4, 6))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log = scrolledtext.ScrolledText(
            log_frame, height=10, wrap="word", state="disabled",
            font=("TkFixedFont", 9),
        )
        self.log.grid(row=0, column=0, sticky="nsew")

        style = ttk.Style(self.root)
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Accent.TButton", font=("TkDefaultFont", 10, "bold"))

    def _sync_mode(self) -> None:
        usb = self.mode_var.get() == "usb"
        if usb:
            self.usb_frame.grid()
            self.wifi_frame.grid_remove()
        else:
            self.usb_frame.grid_remove()
            self.wifi_frame.grid()
            self.host_entry.focus_set()

    def _append_log(self, level: str, message: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", f"[{level}] {message}\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _set_running(self, running: bool) -> None:
        self.connect_button.configure(state="disabled" if running else "normal")
        self.disconnect_button.configure(state="normal" if running else "disabled")
        self.copy_button.configure(state="normal" if running else "disabled")
        self.refresh_button.configure(state="disabled" if running else "normal")
        self.device_combo.configure(state="disabled" if running else "readonly")

    # ------------------------------------------------------------------- devices
    def refresh_devices(self) -> None:
        self.device_var.set("Scanning for USB devices...")
        threading.Thread(target=self._scan_devices, daemon=True).start()

    def _scan_devices(self) -> None:
        try:
            adb = find_adb()
            devices = [device for device in list_devices(adb) if device.online]
        except TransportError as exc:
            self.events.put(("devices_error", str(exc)))
            return
        self.events.put(("devices", devices))

    # ----------------------------------------------------------------- connection
    def connect(self) -> None:
        if self.worker and self.worker.is_alive():
            return
        try:
            http_port = self._parse_port(self.http_port_var.get(), "HTTP")
            socks_port = self._parse_port(self.socks_port_var.get(), "SOCKS", allow_zero=True)
            phone_port = self._parse_port(self.phone_port_var.get(), "phone")
        except ValueError as exc:
            messagebox.showerror("Invalid port", str(exc), parent=self.root)
            return

        mode = self.mode_var.get()
        serial = None
        host = ""
        if mode == "usb":
            serial = self._selected_serial()
            if serial is None:
                messagebox.showerror(
                    "No USB device",
                    "No authorized USB device found.\n\n"
                    "Enable USB debugging on the phone, connect the cable, and "
                    "tap Allow on the 'Allow USB debugging?' prompt, then "
                    "press Refresh.",
                    parent=self.root,
                )
                return
        else:
            host = self.host_var.get().strip()
            if not host:
                messagebox.showerror(
                    "Phone address required",
                    "Enter the phone's IP address (usually 192.168.49.1).",
                    parent=self.root,
                )
                return

        if http_port == 0 and socks_port == 0:
            messagebox.showerror(
                "No proxy ports",
                "Enable at least one of the HTTP or SOCKS ports.",
                parent=self.root,
            )
            return

        self._append_log("INFO", f"Connecting in {mode.upper()} mode...")
        self.status_var.set("Connecting...")
        self.running_var.set("Connecting...")
        self._set_running(True)

        self.worker = threading.Thread(
            target=self._worker_main,
            args=(mode, host, phone_port, serial, http_port, socks_port),
            daemon=True,
        )
        self.worker.start()

    def disconnect(self) -> None:
        loop = self.loop
        stop_event = self.stop_event
        if loop is not None and stop_event is not None:
            try:
                loop.call_soon_threadsafe(stop_event.set)
            except RuntimeError:
                pass
        self.status_var.set("Stopping...")
        self.disconnect_button.configure(state="disabled")

    def _worker_main(
        self,
        mode: str,
        host: str,
        phone_port: int,
        serial: Optional[str],
        http_port: int,
        socks_port: int,
    ) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.loop = loop
        try:
            loop.run_until_complete(
                self._session(mode, host, phone_port, serial, http_port, socks_port)
            )
        except Exception as exc:  # noqa: BLE001 - shown in the UI
            LOG.error("%s", exc)
            self.events.put(("error", str(exc)))
        finally:
            self.loop = None
            self.stop_event = None
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                pass
            loop.close()
            self.events.put(("stopped", ""))

    async def _session(
        self,
        mode: str,
        host: str,
        phone_port: int,
        serial: Optional[str],
        http_port: int,
        socks_port: int,
    ) -> None:
        stop = asyncio.Event()
        self.stop_event = stop
        adb: Optional[str] = None
        active_serial: Optional[str] = None
        forwarded = False
        servers: List[asyncio.AbstractServer] = []
        proxy_snapshot: Optional[Dict[str, object]] = None

        try:
            if mode == "usb":
                adb = find_adb()
                LOG.info("Using adb: %s", adb)
                device = await asyncio.to_thread(
                    pick_device, list_devices(adb), serial
                )
                active_serial = device.serial
                await asyncio.to_thread(
                    add_forward,
                    adb,
                    active_serial,
                    DEFAULT_LOCAL_PORT,
                    f"tcp:{phone_port}",
                )
                forwarded = True
                LOG.info(
                    "adb forward: tcp:%s -> tcp:%s (%s)",
                    DEFAULT_LOCAL_PORT, phone_port, active_serial,
                )
                upstream_host, upstream_port = "127.0.0.1", DEFAULT_LOCAL_PORT
            else:
                upstream_host, upstream_port = host, phone_port
                LOG.info("Using Wi-Fi proxy %s:%s", upstream_host, upstream_port)

            LOG.info("Waiting for the phone tethering proxy...")
            await wait_for_proxy(upstream_host, upstream_port, timeout=20.0)

            try:
                servers = await start_proxy_servers(
                    upstream_host,
                    upstream_port,
                    "127.0.0.1",
                    http_port or None,
                    socks_port or None,
                )
            except OSError as exc:
                raise TransportError(
                    f"could not listen on the local proxy ports ({exc}). "
                    "Another LinkBridge window or another program may be using them."
                ) from exc
            if http_port and systemproxy.supported():
                try:
                    proxy_snapshot = systemproxy.enable(f"127.0.0.1:{http_port}")
                except OSError:
                    LOG.warning(
                        "could not change the system proxy settings; set the "
                        "proxy manually if your apps stay offline",
                        exc_info=True,
                    )
                else:
                    LOG.info(
                        "System proxy set to 127.0.0.1:%s for this session.",
                        http_port,
                    )
            parts = []
            if http_port:
                parts.append(f"HTTP http://127.0.0.1:{http_port}")
            if socks_port:
                parts.append(f"SOCKS socks5h://127.0.0.1:{socks_port}")
            summary = "  |  ".join(parts)
            LOG.info("Connected. Local proxies: %s", summary)
            self.events.put(("running", summary))

            await stop.wait()
        finally:
            if proxy_snapshot is not None:
                systemproxy.restore(proxy_snapshot)
                LOG.info("Restored the previous system proxy settings.")
            for server in servers:
                server.close()
            for server in servers:
                try:
                    await server.wait_closed()
                except Exception:
                    pass
            if forwarded and adb is not None:
                await asyncio.to_thread(
                    remove_forward, adb, active_serial, DEFAULT_LOCAL_PORT
                )
                LOG.info("Removed adb forward.")

    # ------------------------------------------------------------------- helpers
    def _selected_serial(self) -> Optional[str]:
        value = self.device_var.get()
        for device in self.devices:
            label = self._device_label(device)
            if label == value:
                return device.serial
        return None

    @staticmethod
    def _device_label(device: AdbDevice) -> str:
        return f"{device.serial} — {device.model}" if device.model else device.serial

    @staticmethod
    def _parse_port(value: str, name: str, allow_zero: bool = False) -> int:
        try:
            port = int(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{name} port must be a number.") from exc
        minimum = 0 if allow_zero else 1
        if not minimum <= port <= 65535:
            raise ValueError(f"{name} port must be between {minimum} and 65535.")
        return port

    def copy_settings(self) -> None:
        http_port = self.http_port_var.get().strip()
        socks_port = self.socks_port_var.get().strip()
        lines = []
        if http_port and http_port != "0":
            lines.append(f"export http_proxy=http://127.0.0.1:{http_port}")
            lines.append(f"export https_proxy=http://127.0.0.1:{http_port}")
        if socks_port and socks_port != "0":
            lines.append(f"export all_proxy=socks5h://127.0.0.1:{socks_port}")
        text = "\n".join(lines)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.status_var.set("Proxy settings copied to clipboard.")

    def _drain_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "log":
                    self._append_log(event[1], event[2])
                elif kind == "devices":
                    self._apply_devices(event[1])
                elif kind == "devices_error":
                    self.devices = []
                    self.device_var.set("adb not available")
                    self._append_log("WARN", str(event[1]))
                elif kind == "running":
                    self.running_var.set(f"Connected — {event[1]}")
                    if systemproxy.supported():
                        self.status_var.set(
                            "Internet is active. Apps that use Windows proxy "
                            "settings now go through LinkBridge."
                        )
                    else:
                        self.status_var.set("Tethering is active.")
                    self._set_running(True)
                elif kind == "error":
                    self.running_var.set("Not connected")
                    self.status_var.set("Connection failed.")
                    self._set_running(False)
                    messagebox.showerror("Connection failed", str(event[1]), parent=self.root)
                elif kind == "stopped":
                    self.running_var.set("Not connected")
                    self.status_var.set("Ready")
                    self._set_running(False)
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._drain_events)

    def _apply_devices(self, devices: object) -> None:
        self.devices = list(devices)  # type: ignore[arg-type]
        labels = [self._device_label(device) for device in self.devices]
        self.device_combo.configure(values=labels)
        if labels:
            self.device_var.set(labels[0])
        else:
            self.device_var.set("No USB device found")
            self._append_log(
                "WARN",
                "No authorized USB device. Enable USB debugging, then tap Allow "
                "on the phone's 'Allow USB debugging?' prompt.",
            )

    def _load_window_icon(self) -> None:
        icon_path = ASSETS / "linkbridge-128.png"
        if not icon_path.exists():
            return
        try:
            self._window_icon = tk.PhotoImage(file=str(icon_path))
            self.root.iconphoto(True, self._window_icon)
        except tk.TclError:
            pass

    def _show_about(self) -> None:
        about = tk.Toplevel(self.root)
        about.title(f"About {__product__}")
        about.transient(self.root)
        about.resizable(False, False)
        about.grab_set()

        frame = ttk.Frame(about, padding=24)
        frame.pack(fill="both", expand=True)

        icon_path = ASSETS / "linkbridge-64.png"
        if icon_path.exists():
            try:
                self._about_icon = tk.PhotoImage(file=str(icon_path))
                ttk.Label(frame, image=self._about_icon).pack()
            except tk.TclError:
                pass

        ttk.Label(
            frame, text=__product__, font=("TkDefaultFont", 20, "bold")
        ).pack(pady=(8, 0))
        ttk.Label(
            frame,
            text="Connect your phone. Share your internet.",
            foreground="#555",
        ).pack()
        ttk.Label(
            frame, text=f"Version {__version__}", foreground="#777"
        ).pack(pady=(4, 12))

        info = ttk.Frame(frame)
        info.pack(fill="x")
        rows = (
            ("Publisher", __publisher__),
            ("Developer", __developer__),
            ("Support", __support_email__),
            ("License", "MIT"),
        )
        for index, (label, value) in enumerate(rows):
            ttk.Label(info, text=label, foreground="#666").grid(
                row=index, column=0, sticky="w", padx=(0, 12), pady=1
            )
            ttk.Label(info, text=value).grid(
                row=index, column=1, sticky="w", pady=1
            )

        ttk.Separator(frame).pack(fill="x", pady=12)
        ttk.Label(
            frame,
            text=(
                "LinkBridge is an independent application. The phone runs the "
                "LinkBridge Android companion with sharing activated."
            ),
            wraplength=390,
            justify="left",
            foreground="#555",
        ).pack(anchor="w")

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(14, 0))
        ttk.Button(
            buttons, text="Third-party notices", command=self._show_notices
        ).pack(side="left")
        ttk.Button(buttons, text="Close", command=about.destroy).pack(side="right")

        about.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - about.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - about.winfo_height()) // 2
        about.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        about.focus_set()

    def _show_notices(self) -> None:
        messagebox.showinfo(
            "Third-party notices",
            "LinkBridge is MIT licensed.\n\n"
            "Runtime dependencies (not bundled on Linux; bundled in the "
            "Windows executables):\n"
            "  Python - PSF License\n"
            "  Tcl/Tk - BSD-style license\n"
            "  adb (optional, USB) - Apache License 2.0\n\n"
            "The LinkBridge Android companion is original MIT-licensed code "
            "and is not bundled with the desktop app.\n\n"
            "See THIRD_PARTY_NOTICES.md in the installation directory for "
            "the full notice.",
            parent=self.root,
        )

    def _on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askokcancel(
                "Quit",
                "Tethering is active. Disconnect and quit?",
                parent=self.root,
            ):
                return
            self.disconnect()
            self.worker.join(timeout=3)
        self.root.destroy()


def run_gui() -> int:
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"error: cannot start the graphical interface: {exc}")
        print("Install Tk support (Debian/Ubuntu: sudo apt install python3-tk) "
              "or use the command line: linkbridge run --usb")
        return 1
    App(root)
    root.mainloop()
    return 0
