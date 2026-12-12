# Changelog

All notable changes to LinkBridge are documented here.

## [Unreleased]

### Added

- The Windows builds bundle `adb` (Android platform-tools) next to the
  executables, so USB mode no longer asks the user to install platform-tools or
  run adb commands. `LINKBRIDGE_ADB` and `ADB` still override the lookup.
- Clear guidance when the phone is connected but has not authorized the
  computer, when it is offline, and when several devices are attached.

### Changed

- A bundled `platform-tools` folder is preferred over `PATH`, so a matching
  `adb` is used when one ships with the app.

### Fixed

- `adb devices` server chatter is no longer parsed as a device.

## [0.2.2] - 2026-12-11

### Added

- **Windows tray icon.** The desktop app is now a single icon: one click
  connects, the next click disconnects. Right click for the menu (open the
  window, quit). Launching the shortcut again toggles the running icon instead
  of opening a second copy.
- The desktop app installs the Android companion by itself the first time (the
  APK ships with the installer) and starts or stops sharing on the phone over
  USB debugging, so the phone needs no manual steps.
- A stuck phone app is restarted automatically before reporting a failure.
- The desktop app checks the phone proxy with a real `CONNECT` and keeps
  retrying while the phone app starts, instead of trusting `adb forward` (which
  accepts connections even when the phone port is closed).
- The previous Windows proxy settings are kept on disk, so a crashed or killed
  session is repaired the next time the app starts.
- `linkbridge tray`, `activate`, `toggle`, `status`, and `quit` commands.

### Changed

- `LinkBridge.exe` starts the tray icon instead of the window. The window is
  still available from the tray menu, for Wi-Fi mode and port settings.

### Fixed

- Plain `http://` pages and programs work through the proxy. They used to be
  rejected by the phone proxy with `501` because only `CONNECT` is accepted;
  the desktop app now opens a tunnel and sends the request through it.
- Starting the app clears a Windows proxy setting that points at a LinkBridge
  proxy which is no longer running, which used to break Chrome and other
  programs that honour the system proxy (WhatsApp and other apps that ignore
  it kept working).
- If another LinkBridge copy still holds the local proxy port, this session
  uses a free port instead of failing and leaving the system proxy dead.
- While connected the app checks the phone every 15 seconds. If the phone
  stops answering it restarts the phone app; if that does not help it
  disconnects and restores the Windows proxy instead of leaving the PC
  pointed at a dead proxy.

## [Android 0.2.1] - 2026-12-11

### Added

- The companion screen now shows **Connected to the computer** while the
  desktop app is using it, the live download and upload speed, and how much
  data the current session has received and sent.
- The proxy counts bytes per tunnel and keeps accepting clients even if one
  client cannot be handled.

## [Android 0.2.0] - 2026-12-11

### Added

- Invisible `AutoStartActivity` so the desktop app can start or stop sharing
  without the user touching the phone.
- The installer grants the notification permission, so sharing starts silently.

## [0.2.1] - 2026-12-11

### Added

- On Windows, the desktop app now points the system proxy at LinkBridge while a
  session is active and restores the previous settings when it stops, so
  browsers and other Windows apps work without manual proxy setup.
- `linkbridge run --system-proxy` for the same behaviour from the command line.

### Changed

- The app now explains what it does in its own terms; references to other
  tethering products were removed from the interface, docs, and notices.
- Clearer error message when another program already uses the local proxy ports.

## [Android 0.1.0] - 2026-12-09

### Added

- First-party Android companion app for LinkBridge.
- HTTP `CONNECT` and SOCKS5 proxy on TCP port 8000, reachable over
  `adb forward` (USB) or Wi-Fi.
- Foreground service so the proxy keeps running with the screen off.
- Start/stop screen with USB and Wi-Fi instructions.
- Debug-signed APK build script with no Gradle dependency, plus desktop-JVM
  tests for the proxy core.

### Notes

- Preview release. The APK is signed with a local debug key for sideloading.
- TCP only; UDP and full-device VPN routing are not provided.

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

- Initial Linux HTTP/SOCKS client for the phone tethering proxy.
- USB (`adb forward`) and Wi-Fi transport support.
- Command-line interface with `devices`, `probe`, and `run`.
