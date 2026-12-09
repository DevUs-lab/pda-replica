# Linux dependencies and supported distributions

This document records the dependency audit for LinkBridge 0.2.0.

## Runtime dependencies

### Required

| Component | Version | Why | Bundled? |
| --- | --- | --- | --- |
| Python | 3.9+ | Runs LinkBridge | No |
| Python standard library | matching Python | CLI, asyncio proxies, adb wrapper | No |
| Tkinter (Tk 8.6+) | matching Python | Graphical application | No |

No third-party Python packages are imported at runtime. The proxy, transport,
CLI, and GUI use only the standard library.

### Optional

| Component | Version | Why | Bundled? |
| --- | --- | --- | --- |
| Android platform-tools (`adb`) | any current release | USB mode forwarding | No |
| `tun2socks` | v2.x | Optional transparent routing | No |
| Pillow | any | Regenerating icons during development | No |

## Graphical environment

* The GUI requires an X11 or Wayland session with Tk available.
* The CLI (`linkbridge run`, `probe`, `devices`) works headless.
* No root privileges are required for normal proxy use. Root is only needed for
  optional transparent routing.

## Distribution matrix

| Distribution | Status | Install method | Tk package | adb package |
| --- | --- | --- | --- | --- |
| Debian 12+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Ubuntu 22.04+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Linux Mint 21+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Pop!_OS 22.04+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Fedora 38+ | Supported via installer | `install.sh` | `python3-tkinter` | `android-tools` |
| RHEL 9+ / Rocky 9+ | Supported via installer | `install.sh` | `python3-tkinter` | `android-tools` |
| Arch Linux / Manjaro | Supported via installer | `install.sh` | `tk` | `android-tools` |
| openSUSE Leap 15.5+ | Supported via installer | `install.sh` | `python3-tk` | `android-tools` |
| Alpine / musl | Not officially tested | `install.sh` | `py3-tkinter` | `android-tools` |

The code is architecture-independent and runs on x86_64, ARM64, and other
Python-supported Linux architectures.

## Packaging outputs

* `install.sh` - portable per-user install; works on any distribution with
  Python 3.9+ and Tk.
* `linkbridge_<version>_all.deb` - Debian/Ubuntu package with desktop entry,
  icons, and documentation.
* `linkbridge-<version>-py3-none-any.whl` - Python wheel.
* `linkbridge-<version>.tar.gz` - source distribution.

No proprietary binaries, including PdaNet APKs or desktop executables, are
included in any package.
