# Third-party notices

LinkBridge is an independent application published by **DevUsPK** and developed
by **Umair Saeed**. It is not affiliated with, endorsed by, or sponsored by the
authors of PdaNet or FoxFi.

## Project code

The LinkBridge source code and its generated icon files are original work and
are licensed under the MIT License.

## Runtime dependencies

### Linux packages and source installs

These components are installed separately by the user or the operating system
package manager and are not bundled:

| Component | Needed for | License |
| --- | --- | --- |
| Python 3.9+ | Running LinkBridge | Python Software Foundation License |
| Tcl/Tk | Graphical interface (`linkbridge gui`) | BSD-style Tcl/Tk license |
| Android platform-tools (`adb`) | USB mode only | Apache License 2.0 |

### Windows executables

The Windows `LinkBridge.exe` and `linkbridge-cli.exe` builds bundle the Python
runtime and the Tcl/Tk libraries so that Python does not have to be installed
separately. Those components remain under their respective licenses:

| Component | License |
| --- | --- |
| Python runtime | Python Software Foundation License |
| Tcl/Tk libraries | BSD-style Tcl/Tk license |
| PyInstaller bootloader | GPL 2.0 with the PyInstaller exception |

The PyInstaller bootloader is the only third-party executable code embedded in
the Windows builds. Its source is available at
<https://github.com/pyinstaller/pyinstaller>. `adb` is still a separate optional
dependency for USB mode and is not bundled.

## Optional phone-side software

LinkBridge communicates with the tethering proxy exposed by a compatible
Android application. The PdaNet+ / FoxFi application is proprietary third-party
software: it is **not** distributed with LinkBridge, and no PdaNet code, logo,
icon, or other asset is included. Compatibility with that application does not
imply endorsement or partnership.

### LinkBridge Android companion

The first-party companion in `android/` is original code licensed under the same
MIT License. It uses only the Android framework and the Java standard library;
it does not bundle third-party SDKs, analytics, or advertising libraries. Its
launcher and notification icons are generated from LinkBridge's original icon.
The preview APK is signed with a locally generated debug key, not a public
certificate authority.

If you prefer not to use a third-party tethering app, use Android's built-in
USB tethering or Wi-Fi hotspot, which does not require LinkBridge.

## Trademarks

"PdaNet", "FoxFi", "Android", "Windows", "Linux", and other names are trademarks
of their respective owners. They are used only for factual compatibility
descriptions.
