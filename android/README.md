# LinkBridge Companion (Android)

The first-party Android app for LinkBridge. It opens an HTTP `CONNECT` and
SOCKS5 proxy on TCP port **8000**, so the LinkBridge desktop app can use this
phone's internet over USB or Wi-Fi.

**Status:** preview, version 0.2.1. The proxy core is covered by an automated
desktop-JVM test and the app runs on a physical Android phone (Infinix X6837)
over USB.

## What it does

* Runs a foreground service so the proxy stays alive with the screen off.
* Accepts HTTP `CONNECT` tunnels and SOCKS5 `CONNECT` requests.
* Shows **Connected to the computer**, the live download/upload speed, and the
  data used by the current session while the desktop app is attached.
* Binds to all interfaces so both `adb forward` (USB) and hotspot clients
  (Wi-Fi) can reach it.
* Uses only the Android framework and the Java standard library: no third-party
  SDKs, no root, and no VPN service.

It is a TCP proxy, not a full VPN. UDP traffic (QUIC, DNS over UDP, WireGuard) is
not carried. The proxy has no authentication, so stop sharing when you are done
and use it only on networks you trust.

## Build

You need:

* JDK 17 or newer (`javac`, `keytool`, `jar`)
* Android SDK with a platform for API 34 or newer and build-tools containing
  `aapt2`, `zipalign`, and `apksigner`
* Python 3.9 or newer

No Gradle installation is required. Set `ANDROID_HOME` if the SDK is not in a
standard location, then run from the repository root:

```bash
python android/build.py
```

The script runs the proxy tests first and then produces:

```
dist/LinkBridge-0.2.1-android.apk
```

Use `python android/build.py --test` to run only the proxy tests, or
`--skip-tests` to skip them while building.

The APK is signed with a local debug key (`android/.debug.keystore`, created on
first build and excluded from git). That is fine for sideloading. For store
distribution, replace the signing step with your own release keystore.

## Install

With the phone connected and USB debugging enabled:

```bash
adb install -r dist/LinkBridge-0.2.1-android.apk
```

Or copy the APK to the phone and open it, allowing installation from that app
when prompted. The package name is `com.devuspk.linkbridge`.

## Use over USB

1. Connect the USB cable and accept the USB debugging prompt.
2. The Windows desktop app installs this app and starts sharing by itself. To
   do it by hand, open **LinkBridge** on the phone and press **Start sharing**.
3. On the computer:

   ```bash
   adb forward tcp:18000 tcp:8000
   linkbridge run --usb
   ```

4. Use the local proxies at `http://127.0.0.1:8888` and
   `socks5h://127.0.0.1:1080`, or open the desktop GUI and press **Connect** in
   USB mode.

## Use over Wi-Fi

1. Put the computer and phone on the same Wi-Fi network, or join the phone's
   hotspot.
2. On the phone, press **Start sharing**.
3. Find the phone's IP address (for a hotspot this is often `192.168.43.1`).
4. On the computer:

   ```bash
   linkbridge run --host 192.168.43.1
   ```

You can also point a client straight at the phone:

```bash
curl -x http://192.168.43.1:8000 https://ifconfig.me
```

## Test

```bash
python android/build.py --test
```

The test starts a local echo server and checks HTTP `CONNECT`, SOCKS5, and
rejection of unsupported plain HTTP requests. It does not need a phone or the
Android SDK.

## Layout

| Path | Purpose |
| --- | --- |
| `AndroidManifest.xml` | Permissions, activity, and foreground service |
| `src/com/devuspk/linkbridge/MainActivity.java` | Single-screen UI |
| `src/com/devuspk/linkbridge/ProxyService.java` | Foreground service and notification |
| `src/com/devuspk/linkbridge/ProxyServer.java` | HTTP `CONNECT` and SOCKS5 proxy |
| `test/com/devuspk/linkbridge/ProxyServerTest.java` | Desktop-JVM proxy test |
| `build.py` | Dependency-free APK build script |
| `res/` | Strings, notification icon, launcher icons |

## Security and carrier notes

* The listener has no password. Anyone who can reach port 8000 on the phone can
  use it as a proxy.
* Traffic leaves through this app, so carrier tethering detection and plan rules
  may still apply. LinkBridge does not promise to bypass them.
* LinkBridge is independent software by DevUsPK (developer Umair Saeed).
