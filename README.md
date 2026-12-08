# pda-replica

An open-source **Linux client for PdaNet+** (FoxFi) USB and Wi-Fi tethering.

The official PdaNet desktop client only ships for Windows and macOS. This
project reimplements the client side for Linux by talking to the proxy that the
PdaNet+ Android app already exposes, so no proprietary desktop binary is
required.

> This is an independent, unofficial project. It is not affiliated with or
> endorsed by PdaNet/FoxFi. No proprietary PdaNet binaries are distributed
> here.

## How it works

The PdaNet+ app exposes a standard HTTP proxy (including `CONNECT`) and
SOCKS4/SOCKS5 on the phone:

| Mode | Phone endpoint |
| --- | --- |
| Wi-Fi hotspot / Wi-Fi Direct | `<phone-ip>:8000` (fallback `8001`) |
| USB (adb) | forward a local port to the phone's proxy, e.g. `adb forward tcp:18000 tcp:8000` |

pda-replica turns that into two local endpoints:

* an **HTTP proxy** (`http://127.0.0.1:8888`) for `http_proxy` / `https_proxy`;
* a **SOCKS5 proxy** (`socks5h://127.0.0.1:1080`) for tools that only speak
  SOCKS.

Everything is tunnelled with an HTTP `CONNECT` to the phone, so only one
upstream protocol has to be understood.

```
apps ──► local HTTP/SOCKS proxy ──► PdaNet+ phone proxy ──► mobile data
              (pda-replica)            (port 8000)
```

## Requirements

* Linux with Python 3.9+.
* The PdaNet+ app running on the phone with tethering activated.
* USB mode: Android platform-tools (`adb`) and **USB debugging** enabled.
* Wi-Fi mode: the phone hotspot/Wi-Fi Direct network joined by the Linux box.

## Install

```bash
git clone https://github.com/DevUs-lab/pda-replica.git
cd pda-replica
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Without installing, you can also run `python3 -m pdareplica ...`.

## Quick start

### Wi-Fi / hotspot

Start Wi-Fi tethering in PdaNet+, join the phone's network, then:

```bash
pdareplica probe --host 192.168.49.1
pdareplica run --host 192.168.49.1
```

### USB

Enable USB debugging, connect the cable, and activate **USB mode** in PdaNet+.
Then:

```bash
pdareplica devices
pdareplica run --usb
```

`run` picks the only authorized adb device, creates
`adb forward tcp:18000 tcp:8000`, and removes the forward when it exits.

### Use it

In another terminal (or in the same shell after the exports printed by `run`):

```bash
export http_proxy=http://127.0.0.1:8888
export https_proxy=http://127.0.0.1:8888
export all_proxy=socks5h://127.0.0.1:1080

curl https://ifconfig.me
```

To make the proxy available to other machines on your LAN, pass
`--listen 0.0.0.0`. Only do this on a trusted network: the proxy has no
authentication.

## Commands

```
pdareplica devices                  # list adb devices
pdareplica probe --host IP          # check the phone proxy
pdareplica run --usb                # USB mode (default when --host is omitted)
pdareplica run --host IP            # Wi-Fi mode
pdareplica run --upstream HOST:PORT # use an already-forwarded proxy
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

## Transparent (system-wide) tethering

Proxy environment variables do not cover every program. For a full
"default route through the phone" setup, run pda-replica's SOCKS proxy and feed
it to a TUN-to-SOCKS tool such as
[tun2socks](https://github.com/xjasonlyu/tun2socks). See
[docs/transparent.md](docs/transparent.md) for a root-only recipe.

## Development

```bash
python3 -m unittest discover -s tests -v
```

The test suite uses a fake upstream proxy, so it does not require a phone or
adb.

## Limitations

* USB mode assumes the PdaNet+ proxy is reachable on the phone's TCP port 8000
  through `adb forward`. If your app version only exposes the custom
  `localabstract:pdanet` relay in USB mode, use Wi-Fi mode for now.
* Only TCP is forwarded. UDP (QUIC, DNS over UDP, WireGuard) is not tunnelled by
  the local HTTP/SOCKS front-end; transparent mode with tun2socks can carry UDP.
* The proxy is unauthenticated, matching the phone side. Keep `--listen` on
  loopback unless you trust the network.

## License

MIT. See [LICENSE](LICENSE).
