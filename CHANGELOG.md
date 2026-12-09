# Changelog

All notable changes to LinkBridge are documented here.

## [0.2.0] - 2026-12-09

### Changed

- Rebranded the application as **LinkBridge** (publisher: DevUsPK, developer:
  Umair Saeed).
- New original bridge/link application icon in SVG and PNG sizes.
- New graphical desktop application with USB/Wi-Fi mode selection, live log,
  clipboard proxy settings, and an About dialog.
- New desktop entry, application metadata, and Debian package.
- Windows GUI (`LinkBridge.exe`) and CLI (`linkbridge-cli.exe`) executables,
  a per-user setup program, and a portable ZIP.
- Added portable `install.sh` and `uninstall.sh`.
- Added GitHub release workflow for Linux and Windows artifacts.
- Documented Linux dependencies and supported distributions.

### Preserved

- HTTP `CONNECT` and plain HTTP proxy behaviour.
- SOCKS5 and SOCKS4/4a proxy behaviour.
- adb USB forwarding and Wi-Fi proxy transport.
- Transparent tethering recipe with tun2socks.

## [0.1.0] - 2026-12-08

### Added

- Initial Linux HTTP/SOCKS client for the PdaNet+ phone proxy.
- USB (`adb forward`) and Wi-Fi transport support.
- Command-line interface with `devices`, `probe`, and `run`.
