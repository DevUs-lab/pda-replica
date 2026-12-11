"""Entry point for the Windows GUI executable (PyInstaller).

With no arguments the app behaves like its tray icon: one click connects, the
next click disconnects. Passing a command (``gui``, ``status``, ...) runs the
normal command line.
"""

from __future__ import annotations

import sys


def main() -> int:
    from linkbridge.cli import main as cli_main

    arguments = sys.argv[1:] or ["activate"]
    try:
        return cli_main(arguments)
    except Exception as exc:  # pragma: no cover - last-resort GUI error
        try:
            import tkinter.messagebox as messagebox

            messagebox.showerror("LinkBridge", str(exc))
        except Exception:
            print(f"LinkBridge failed to start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
