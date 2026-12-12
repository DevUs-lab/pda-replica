# Dependencies and supported systems

This document records the dependency audit for the LinkBridge 0.2.1 desktop
app and the 0.1.0 Android companion.

## Runtime dependencies

### Linux source and installer

| Component | Version | Why | Bundled? |
| --- | --- | --- | --- |
| Python | 3.9+ | Runs LinkBridge | No |
| Python standard library | matching Python | CLI, asyncio proxies, adb wrapper | No |
| Tkinter (Tk 8.6+) | matching Python | Graphical application | No |

No third-party Python packages are imported at runtime. The proxy, transport,
CLI, and GUI use only the standard library.

### Windows executables

| Component | Why | Bundled in `.exe`? |
| --- | --- | --- |
| Python runtime | Runs LinkBridge | Yes |
| Tcl/Tk | Graphical application | Yes |
| PyInstaller bootloader | Launches the frozen executables | Yes |

The Windows setup and portable ZIP are self-contained; users do not need to
install Python. Windows users building from source need Python 3.9+ with Tk.

### Optional

| Component | Version | Why | Bundled? |
| --- | --- | --- | --- |
| Android platform-tools (`adb`) | any current release | USB mode forwarding | Windows builds: yes; Linux: no |
| `tun2socks` | v2.x | Optional transparent routing on Linux | No |
| Pillow | any | Regenerating icons during development | No |
| PyInstaller | 6.x | Building Windows executables | No |

### Android companion

The companion app is normal Android app code with no third-party libraries.
Building the APK does not require Gradle.

| Component | Version | Why | Bundled in APK? |
| --- | --- | --- | --- |
| Android framework | API 23+ device, compiled against API 34+ | App runtime | Platform-provided |
| JDK | 17+ | `javac`, `keytool`, `jar` | No |
| Android SDK build-tools | any current release with `aapt2`, `zipalign`, `apksigner` | Building and signing | No |
| Python | 3.9+ | `android/build.py` | No |

The APK is signed with a locally generated debug key for sideloading. No
third-party SDKs, analytics, or advertising libraries are included.

## Graphical environment

* **Linux:** the GUI requires an X11 or Wayland session with Tk available.
* **Windows:** the GUI is a native windowed executable; no separate runtime is
  required.
* The CLI (`linkbridge run`, `probe`, `devices`) works headless.
* No root or administrator privileges are required for normal proxy use. Root is
  only needed for optional transparent routing on Linux.

## Supported systems

| System | Status | Install method | Tk | adb |
| --- | --- | --- | --- | --- |
| Windows 10/11 x64 | Supported | `.exe` setup, portable ZIP | bundled | bundled |
| Debian 12+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Ubuntu 22.04+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Linux Mint 21+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Pop!_OS 22.04+ | Supported | `.deb`, `install.sh` | `python3-tk` | `adb` |
| Fedora 38+ | Supported via installer | `install.sh` | `python3-tkinter` | `android-tools` |
| RHEL 9+ / Rocky 9+ | Supported via installer | `install.sh` | `python3-tkinter` | `android-tools` |
| Arch Linux / Manjaro | Supported via installer | `install.sh` | `tk` | `android-tools` |
| openSUSE Leap 15.5+ | Supported via installer | `install.sh` | `python3-tk` | `android-tools` |
| Alpine / musl | Not officially tested | `install.sh` | `py3-tkinter` | `android-tools` |
| Android 6.0+ (companion) | Supported (preview) | APK | n/a | n/a |

The Python code is architecture-independent and runs on x86_64, ARM64, and other
Python-supported Linux architectures. The Windows build targets x64; Windows on
ARM64 may run it under emulation but is not officially tested.

## Packaging outputs

* `LinkBridge-<version>-windows-setup.exe` - per-user Windows installer with
  Start Menu shortcut and uninstaller.
* `LinkBridge-<version>-windows-portable.zip` - `LinkBridge.exe`,
  `linkbridge-cli.exe`, and documentation.
* `install.sh` - portable per-user Linux install; works on any distribution with
  Python 3.9+ and Tk.
* `linkbridge_<version>_all.deb` - Debian/Ubuntu package with desktop entry,
  icons, and documentation.
* `linkbridge-<version>-py3-none-any.whl` - Python wheel for Linux.
* `linkbridge-<version>.tar.gz` - source distribution.
* `LinkBridge-<version>-android.apk` - Android companion, debug-signed for
  sideloading; built without Gradle.

No proprietary third-party binaries or desktop executables are included in any
package. The Windows executables bundle the Python/Tcl/Tk
runtimes and the PyInstaller bootloader under their respective licenses; see
`THIRD_PARTY_NOTICES.md`.
