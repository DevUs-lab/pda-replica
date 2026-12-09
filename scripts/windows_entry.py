"""Entry point for the Windows GUI executable (PyInstaller)."""

from __future__ import annotations

import sys


def main() -> int:
    from linkbridge.gui import run_gui

    try:
        return run_gui()
    except Exception as exc:  # pragma: no cover - last-resort GUI error
        try:
            import tkinter.messagebox as messagebox

            messagebox.showerror("LinkBridge", str(exc))
        except Exception:
            print(f"LinkBridge failed to start: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
