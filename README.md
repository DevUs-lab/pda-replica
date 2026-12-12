# LinkBridge

**Connect your phone. Share your internet.**

LinkBridge is a desktop application for **Linux and Windows**, published by
**DevUsPK** and developed by **Umair Saeed**. It lets a computer use an Android
phone's internet connection over **USB** or **Wi-Fi**.

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Platforms: Linux and Windows](https://img.shields.io/badge/platforms-Linux%20%7C%20Windows-0b1f3a.svg)

## Important: how the phone side works

LinkBridge is the **computer side** of the connection, and the repository also
contains the first-party **LinkBridge Android companion app**. The phone runs
that app, which exposes an HTTP/SOCKS proxy on port 8000.

On Windows you normally do not touch the phone at all:

* the desktop app **installs the companion** the first time (the APK is bundled
  with the installer),
* **starts and stops sharing itself** over USB debugging, and
* repairs a stuck phone app automatically.

The Windows build **bundles its own `adb`**, so you never install
platform-tools or run adb commands yourself.

You only enable **Developer options Ã¢â€ â€™ USB debugging** once.

How the phone is reached:

* **USB mode:** `adb` reaches the phone's proxy over the cable. No root and no
  administrator rights.
* **Wi-Fi mode:** the computer joins the same network as the phone and connects
  to the phone's proxy address.

> If you only need ordinary tethering, Android's built-in **USB tethering** or
> **Wi-Fi hotspot** may already be enough and does not require LinkBridge.

## Features

* Desktop GUI for Linux and Windows plus a scriptable CLI.
* USB tethering through `adb forward`, no root or administrator rights required.
* Wi-Fi / hotspot tethering through the phone's proxy address.
* Shares the phone's active VPN: the phone-side proxy opens every connection
  through the phone's default route, so a system-wide VPN is carried to the PC.
* Local HTTP proxy and SOCKS5/SOCKS4a proxy for browsers and command-line
  tools.
* Optional transparent, system-wide routing on Linux with tun2socks.
* Pure Python standard library at runtime: no pip dependencies.
* Linux installer and `.deb`; Windows setup program and portable ZIP.
* First-party Android companion app with HTTP `CONNECT` and SOCKS5 support.

## How it works

```
apps Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€“Âº local HTTP/SOCKS proxy Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€“Âº phone tethering proxy Ã¢â€â‚¬Ã¢â€â‚¬Ã¢â€“Âº mobile data
              (LinkBridge)             (phone app, port 8000)
```

LinkBridge turns the proxy exposed by the phone into two local endpoints:

* an HTTP proxy at `http://127.0.0.1:8888`;
* a SOCKS proxy at `socks5h://127.0.0.1:1080`.

Everything is tunnelled with an HTTP `CONNECT` to the phone, so only one
upstream protocol has to be understood.

## Requirements

### Computer

| Dependency | Linux | Windows |
| --- | --- | --- |
| Operating system | Any current glibc distribution | Windows 10/11 x64 |
| Python | 3.9+ (source/installer) | Bundled in the Windows executables |
| Tkinter | `python3-tk` / `python3-tkinter` / `tk` | Bundled in the Windows executables |
| `adb` | USB mode only | Bundled, no install needed (USB mode only) |

The Linux CLI works headless; the GUI needs an X11 or Wayland session.

### Android phone

* **LinkBridge Companion** with sharing activated.
* Android 6.0 or newer for the companion app.
* **USB mode:** Developer options Ã¢â€ â€™ **USB debugging** enabled.
* **Wi-Fi mode:** the computer and phone on the same Wi-Fi network, or the
  phone's hotspot.

See [docs/requirements.md](docs/requirements.md) for the full dependency and
distribution matrix.

## Install

### Windows (recommended)

Download **`LinkBridge-0.2.2-windows-setup.exe`** from
[Releases](https://github.com/DevUs-lab/pda-replica/releases) and run it.
The installer is per-user (no administrator rights), adds a **LinkBridge**
Start Menu shortcut, includes `adb` for USB mode, and can optionally create a
desktop shortcut.

The installer is not code-signed yet, so Windows SmartScreen may show a
warning. Choose **More info Ã¢â€ â€™ Run anyway** if you trust the download source.

**Portable option:** download
`LinkBridge-0.2.2-windows-portable.zip`, extract it anywhere, and run
`LinkBridge.exe`. For the command line, use `linkbridge-cli.exe`.

For USB mode, just enable **Developer options > USB debugging** once on the
phone. The Windows installer already includes `adb`; you do not need to
download platform-tools.

### Linux

#### Debian / Ubuntu package (recommended)

Download `linkbridge_0.2.2_all.deb` from
[Releases](https://github.com/DevUs-lab/pda-replica/releases) and install it:

```bash
sudo apt install ./linkbridge_0.2.2_all.deb
```

The package adds the **LinkBridge** menu entry and the `linkbridge` command.

#### One-line installer (any distribution)

```bash
curl -fsSL https://raw.githubusercontent.com/DevUs-lab/pda-replica/main/install.sh | sh
```

The installer puts LinkBridge in `~/.local/share/linkbridge`, creates the
`~/.local/bin/linkbridge` command, and adds a desktop entry. Make sure
`~/.local/bin` is on your `PATH`, then launch **LinkBridge** from the menu or:

```bash
linkbridge gui
```

### Android companion

Download `LinkBridge-0.2.1-android.apk` from the **Android companion** release
(tag `android-v0.2.1`) and install it with USB debugging:

```bash
adb install -r LinkBridge-0.2.1-android.apk
```

Or copy the APK to the phone and open it, allowing installs from that app. The
app is signed with a local debug key, so Android may warn about an unknown
developer. See [android/README.md](android/README.md) to build it yourself.

### From source (Linux or Windows)

Linux:

```bash
git clone https://github.com/DevUs-lab/pda-replica.git
cd pda-replica
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
linkbridge gui
```

Windows (PowerShell):

```powershell
git clone https://github.com/DevUs-lab/pda-replica.git
cd pda-replica
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
linkbridge gui
```

### Uninstall

* **Windows:** Settings Ã¢â€ â€™ Apps Ã¢â€ â€™ **LinkBridge** Ã¢â€ â€™ Uninstall, or run the
  uninstaller from the LinkBridge Start Menu folder.
* **Linux `.deb`:** `sudo apt remove linkbridge`
* **Linux one-line installer:** run `uninstall.sh` from the repository or the
  command shown by the installer.

## Usage

### Windows: one icon, one click

The installed **LinkBridge** shortcut starts the tray icon. Left click it to
connect, left click again to disconnect; right click for the menu.

* **Click the icon once** Ã¢â€ â€™ the phone app starts, the USB tunnel opens, the
  Windows proxy is set, and the icon shows *internet through Ã¢â‚¬Â¦*.
* **Click again** Ã¢â€ â€™ sharing stops and your previous Windows proxy settings come
  back exactly.
* **Right click Ã¢â€ â€™ Open LinkBridge window** Ã¢â€ â€™ the full window (Wi-Fi mode, port
  settings, log).
* Launching the shortcut again while the icon is running simply toggles it.

The first run needs **USB debugging** enabled on the phone. `adb` is bundled
with the Windows app and runs automatically; the phone app is installed for you.

Command line equivalent:

```powershell
linkbridge-cli.exe activate   # same as clicking the icon
linkbridge-cli.exe status
linkbridge-cli.exe quit
linkbridge-cli.exe tray --no-connect   # show the icon without connecting
```

### Graphical app

**Windows:** right click the tray icon Ã¢â€ â€™ **Open LinkBridge window**.

**Linux:** open **LinkBridge** from the application menu, or run:

```bash
linkbridge gui
```

Choose **USB** or **Wi-Fi**, then press **Connect**. The app shows the local
proxy addresses and copies them to the clipboard with **Copy proxy settings**.

On the phone you can also open **LinkBridge** and press **Start sharing**
yourself; the companion keeps the proxy alive in a foreground service. While a
computer is connected, that screen shows **Connected to the computer**, the
current download and upload speed, and how much data this session has used.

### Command line

Linux:

```bash
linkbridge devices                  # list adb devices
linkbridge probe --host IP          # check the phone proxy
linkbridge run --usb                # USB mode (default without --host)
linkbridge run --host 192.168.49.1  # Wi-Fi mode
```

Windows (from the install folder, or add it to `PATH`):

```powershell
linkbridge-cli.exe devices
linkbridge-cli.exe probe --host 192.168.49.1
linkbridge-cli.exe run --usb
linkbridge-cli.exe run --host 192.168.49.1
```

Useful options for `run`:

| Option | Default | Meaning |
| --- | --- | --- |
| `--port` | `8000` | phone proxy port |
| `--local-port` | `18000` | local port used for the adb forward |
| `--remote` | `tcp:<port>` | adb forward target |
| `--listen` | `127.0.0.1` | bind address for local proxies |
| `--http-port` | `8888` | local HTTP proxy port (`0` disables) |
| `--socks-port` | `1080` | local SOCKS proxy port (`0` disables) |
| `--serial` | auto | adb device serial |
| `--wait` | `15` | seconds to wait for the phone proxy |
| `--system-proxy` | off | set the Windows system proxy while running |

### Use the proxies

On Windows the desktop app and `run --system-proxy` set the system proxy for you,
so Edge, Chrome, and other apps that follow Windows proxy settings need no
configuration. The previous settings come back when you disconnect.

Everything else can use the local endpoints directly.

Linux / macOS-style shells:

```bash
export http_proxy=http://127.0.0.1:8888
export https_proxy=http://127.0.0.1:8888
export all_proxy=socks5h://127.0.0.1:1080
```

Windows PowerShell:

```powershell
$env:HTTP_PROXY = "http://127.0.0.1:8888"
$env:HTTPS_PROXY = "http://127.0.0.1:8888"
```

Then test with:

```bash
curl https://ifconfig.me
```

To share the proxy with other machines, pass `--listen 0.0.0.0`. Only do this on
a trusted network: the local proxy has no authentication. On Windows, allow the
app through the firewall in that case.

## Transparent (system-wide) tethering on Linux

Proxy environment variables do not cover every program. For full
"default route through the phone" routing, use LinkBridge's SOCKS proxy with a
TUN-to-SOCKS tool such as
[tun2socks](https://github.com/xjasonlyu/tun2socks). See
[docs/transparent.md](docs/transparent.md) for the root-only recipe.

## Supported systems

| System | Recommended install | GUI package | adb package |
| --- | --- | --- | --- |
| Windows 10/11 x64 | `.exe` setup or portable ZIP | bundled | platform-tools |
| Debian 12+, Ubuntu 22.04+ | `.deb` | `python3-tk` | `adb` |
| Fedora 38+, RHEL 9+ | `install.sh` | `python3-tkinter` | `android-tools` |
| Arch Linux, Manjaro | `install.sh` | `tk` | `android-tools` |
| Other glibc Linux with Python 3.9+ | `install.sh` | distro Tk package | platform-tools |

The Python code is architecture-independent; the Windows builds target x64.
Headless Linux servers can use the CLI without Tk.

## Development and tests

```bash
python3 -m unittest discover -s tests -v
python3 scripts/render_icon.py   # regenerate icons (needs Pillow, dev only)
```

Windows build:

```powershell
py -m pip install pyinstaller pillow
python scripts/render_icon.py
./scripts/build-windows.ps1
```

The test suite uses a fake upstream proxy and does not require a phone or adb.

Android companion build and proxy test:

```bash
python android/build.py          # tests, then builds dist/LinkBridge-0.2.1-android.apk
python android/build.py --test   # proxy tests only, no Android SDK needed
```

See [android/README.md](android/README.md) for SDK requirements and install
steps. The APK build needs JDK 17+ and Android SDK build-tools, but no Gradle.

## Packaging and releases

Push a tag such as `v0.2.2` to build a GitHub release containing:

**Linux**

* `linkbridge-0.2.2-py3-none-any.whl`
* `linkbridge-0.2.2.tar.gz`
* `linkbridge_0.2.2_all.deb`
* `install.sh` / `uninstall.sh`

**Windows**

* `LinkBridge-0.2.2-windows-setup.exe`
* `LinkBridge-0.2.2-windows-portable.zip`
* `LinkBridge.exe` and `linkbridge-cli.exe` inside the portable ZIP

The Debian package depends on `python3 (>= 3.9)` and `python3-tk`, and
recommends `adb`.

**Android companion**

Pushing a tag such as `android-v0.2.1` builds and publishes:

* `LinkBridge-0.2.1-android.apk` (preview, debug-signed for sideloading)

The desktop release and the Android companion are versioned separately.

## Limitations and security

* USB mode assumes the phone's proxy is reachable on TCP port 8000 through
  `adb forward`, which the LinkBridge companion provides.
* A system-wide VPN on the phone is shared automatically. If the VPN app is a
  **per-app** VPN, add LinkBridge to that app's allowed list, or its traffic
  will bypass the VPN.
* The Android companion is a TCP proxy, not a VPN. Only TCP is forwarded by the
  local HTTP/SOCKS front-end. UDP (QUIC, DNS over UDP, WireGuard) is not
  tunnelled; transparent mode with tun2socks can carry UDP.
* The phone-side proxy has no authentication and binds to all interfaces. Stop
  sharing when you are done, and use it only on networks you trust.
* The local proxy is unauthenticated. Keep `--listen` on loopback unless you
  trust the network.
* On Windows, LinkBridge runs as a proxy. The taskbar network icon reports the
  physical adapter, not the proxy, so it can still say "no internet" while apps
  are online through LinkBridge.
* LinkBridge does not bypass carrier tethering rules by itself; that behaviour,
  if any, comes from the phone-side app.
* The Windows installer and the Android APK are unsigned for store distribution.

## Third-party notices and license

LinkBridge is MIT licensed. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No proprietary third-party
binaries or assets are distributed in this repository.

## Support

* Publisher: **DevUsPK**
* Developer: **Umair Saeed**
* Email: **umairdevus@gmail.com**
* Issues: <https://github.com/DevUs-lab/pda-replica/issues>
