# LinkBridge

**Connect your phone. Share your internet.**

LinkBridge is a Linux desktop application by **DevUsPK**, developed by **Umair
Saeed**, that lets a Linux computer use an Android phone's internet connection
over **USB** or **Wi-Fi**.

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-0b1f3a.svg)

## Important: how the phone side works

LinkBridge is the **Linux side** of the connection. The phone must run a
compatible tethering app that exposes an HTTP/SOCKS proxy, with tethering
activated:

* **USB mode:** the phone must have **USB debugging** enabled; LinkBridge uses
  `adb` to reach the phone's proxy.
* **Wi-Fi mode:** the Linux computer joins the phone's hotspot / Wi-Fi Direct
  network and connects to the phone's proxy address.

At the moment, the compatible phone app is **PdaNet+ (FoxFi)**. LinkBridge is an
independent project: it is not affiliated with PdaNet/FoxFi, and it does not
include any PdaNet code, logo, or other asset. A first-party LinkBridge Android
companion is the next development milestone.

> If you only need ordinary tethering, Android's built-in **USB tethering** or
> **Wi-Fi hotspot** may already be enough and does not require LinkBridge.

## Features

* Native Linux GUI (`linkbridge gui`) plus a scriptable CLI.
* USB tethering through `adb forward`, no root required.
* Wi-Fi / hotspot tethering through the phone's proxy address.
* Local HTTP proxy and SOCKS5/SOCKS4a proxy for browsers and command-line
  tools.
* Optional transparent, system-wide routing with tun2socks.
* Pure Python standard library at runtime: no pip dependencies.
* Installer, Debian/Ubuntu package, wheel, and source distribution.

## How it works

```
apps ──► local HTTP/SOCKS proxy ──► phone tethering proxy ──► mobile data
              (LinkBridge)             (phone app, port 8000)
```

LinkBridge turns the proxy exposed by the phone into two local endpoints:

* an HTTP proxy at `http://127.0.0.1:8888`;
* a SOCKS proxy at `socks5h://127.0.0.1:1080`.

Everything is tunnelled with an HTTP `CONNECT` to the phone, so only one
upstream protocol has to be understood.

## Requirements

### Linux computer

| Dependency | Needed for | Notes |
| --- | --- | --- |
| Python 3.9+ | Everything | Ships with current distributions |
| Tkinter | GUI only | Debian/Ubuntu: `python3-tk`; Fedora: `python3-tkinter`; Arch: `tk` |
| `adb` | USB mode only | Debian/Ubuntu: `adb`; Fedora: `android-tools`; Arch: `android-tools` |

No third-party Python packages are required. The CLI works on headless systems;
the GUI needs an X11 or Wayland session.

### Android phone

* A compatible tethering app (currently **PdaNet+ / FoxFi**) with tethering
  activated.
* **USB mode:** Developer options → **USB debugging** enabled.
* **Wi-Fi mode:** the phone's hotspot or Wi-Fi Direct network.

See [docs/requirements.md](docs/requirements.md) for the full dependency and
distribution matrix.

## Install

### Debian / Ubuntu package (recommended)

Download `linkbridge_0.2.0_all.deb` from
[Releases](https://github.com/DevUs-lab/pda-replica/releases) and install it:

```bash
sudo apt install ./linkbridge_0.2.0_all.deb
```

The package adds the **LinkBridge** menu entry and the `linkbridge` command.

### One-line installer (any distribution)

```bash
curl -fsSL https://raw.githubusercontent.com/DevUs-lab/pda-replica/main/install.sh | sh
```

The installer puts LinkBridge in `~/.local/share/linkbridge`, creates the
`~/.local/bin/linkbridge` command, and adds a desktop entry. Make sure
`~/.local/bin` is on your `PATH`, then launch **LinkBridge** from the menu or:

```bash
linkbridge gui
```

### From source

```bash
git clone https://github.com/DevUs-lab/pda-replica.git
cd pda-replica
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
linkbridge gui
```

### Uninstall

For the one-line installer:

```bash
curl -fsSL https://raw.githubusercontent.com/DevUs-lab/pda-replica/main/uninstall.sh | sh
```

For the Debian package:

```bash
sudo apt remove linkbridge
```

## Usage

### Graphical app

Open **LinkBridge** from the application menu (category: Network), or run:

```bash
linkbridge gui
```

Choose **USB** or **Wi-Fi**, then press **Connect**. The app shows the local
proxy addresses and copies them to the clipboard with **Copy proxy settings**.

### Command line

```bash
linkbridge devices                  # list adb devices
linkbridge probe --host IP          # check the phone proxy
linkbridge run --usb                # USB mode (default without --host)
linkbridge run --host 192.168.49.1  # Wi-Fi mode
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

### Use the proxies

```bash
export http_proxy=http://127.0.0.1:8888
export https_proxy=http://127.0.0.1:8888
export all_proxy=socks5h://127.0.0.1:1080

curl https://ifconfig.me
```

To share the proxy with other machines, pass `--listen 0.0.0.0`. Only do this on
a trusted network: the local proxy has no authentication.

## Transparent (system-wide) tethering

Proxy environment variables do not cover every program. For full
"default route through the phone" routing, use LinkBridge's SOCKS proxy with a
TUN-to-SOCKS tool such as
[tun2socks](https://github.com/xjasonlyu/tun2socks). See
[docs/transparent.md](docs/transparent.md) for the root-only recipe.

## Supported distributions

| Distribution | Recommended install | GUI package | adb package |
| --- | --- | --- | --- |
| Debian 12+, Ubuntu 22.04+ | `.deb` | `python3-tk` | `adb` |
| Fedora 38+, RHEL 9+ | `install.sh` | `python3-tkinter` | `android-tools` |
| Arch Linux, Manjaro | `install.sh` | `tk` | `android-tools` |
| Other glibc Linux with Python 3.9+ | `install.sh` | distro Tk package | platform-tools |

LinkBridge is pure Python, so the same code runs on x86_64 and ARM64. Headless
servers can use the CLI without Tk.

## Development

```bash
python3 -m unittest discover -s tests -v
python3 scripts/render_icon.py   # regenerate icons (needs Pillow, dev only)
```

The test suite uses a fake upstream proxy and does not require a phone or adb.

## Packaging and releases

Push a tag such as `v0.2.0` to build a GitHub release containing:

* `linkbridge-0.2.0-py3-none-any.whl`
* `linkbridge-0.2.0.tar.gz`
* `linkbridge_0.2.0_all.deb`
* `install.sh` / `uninstall.sh`
* icon and third-party notices

The Debian package depends on `python3 (>= 3.9)` and `python3-tk`, and
recommends `adb`.

## Limitations and security

* USB mode assumes the phone's proxy is reachable on TCP port 8000 through
  `adb forward`. If your phone app only exposes a custom relay socket in USB
  mode, use Wi-Fi mode or wait for the LinkBridge Android companion.
* Only TCP is forwarded by the local HTTP/SOCKS front-end. UDP (QUIC, DNS over
  UDP, WireGuard) is not tunnelled; transparent mode with tun2socks can carry
  UDP.
* The local proxy is unauthenticated, matching the phone side. Keep `--listen`
  on loopback unless you trust the network.
* LinkBridge does not bypass carrier tethering rules by itself; that behaviour,
  if any, comes from the phone-side app.

## Third-party notices and license

LinkBridge is MIT licensed. See [LICENSE](LICENSE) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). No proprietary PdaNet binaries
or assets are distributed in this repository.

## Support

* Publisher: **DevUsPK**
* Developer: **Umair Saeed**
* Email: **umairdevus@gmail.com**
* Issues: <https://github.com/DevUs-lab/pda-replica/issues>
