# pda-replica

An open-source Linux client for **PdaNet+** (FoxFi) USB/Wi-Fi tethering.

The official PdaNet desktop client only ships for Windows and macOS. This project
reimplements the client side for Linux, talking to the PdaNet+ Android app's
built-in proxy so you can tether without the original binary.

## How it works

The PdaNet+ app exposes a standard HTTP proxy (including `CONNECT`) and
SOCKS4/SOCKS5 on the phone:

* **Wi-Fi / hotspot mode** – connect to `<phone-ip>:8000` (fallback `8001`).
* **USB mode** – the app listens on the abstract Unix socket `pdanet`.
  Forward it with `adb forward tcp:8000 localabstract:pdanet` and use
  `127.0.0.1:8000`.

Because the phone speaks plain HTTP/SOCKS, the Linux side only needs to:

1. Establish the transport (`adb forward` or the phone's LAN address).
2. Run a local proxy endpoint for apps that honour `HTTP_PROXY` / SOCKS.
3. Optionally provide transparent system-wide tethering (TUN + tun2socks or
   iptables REDIRECT) for apps that ignore proxy settings.

## Planned layout

```
pda-replica/
├── pdareplica/          # Python package
│   ├── cli.py           # command line entry point
│   ├── transport.py     # ADB / Wi-Fi discovery and forwarding
│   ├── proxy.py         # local HTTP + SOCKS5 proxy front-end
│   └── tunnel.py        # optional transparent TUN mode
├── tests/
├── pyproject.toml
└── README.md
```

## Status

Early development. See the issues/commits for progress.

## Disclaimer

This is an independent, unofficial project. It is not affiliated with or
endorsed by PdaNet/FoxFi. "PdaNet" is a trademark of its respective owner.
No proprietary PdaNet binaries are distributed in this repository.
