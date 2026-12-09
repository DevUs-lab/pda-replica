#!/usr/bin/env python3
"""Build the LinkBridge Android companion APK without Gradle.

Requirements:
  * JDK 17+ (javac, keytool, jar)
  * Android SDK build-tools and a platform (android-34 or newer)

The script uses only the Python standard library and runs on Windows, Linux,
and macOS. It builds a debug-signed APK for sideloading; use your own keystore
for store distribution.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
PACKAGE = "com.devuspk.linkbridge"
VERSION_NAME = "0.1.0"
VERSION_CODE = 1
MIN_SDK = 23
TARGET_SDK = 34
REQUIRED_TOOLS = ("aapt2", "zipalign")


def sdk_root() -> Path:
    candidates = []
    for variable in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(variable)
        if value:
            candidates.append(Path(value))
    home = Path.home()
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.append(Path(local_app_data) / "Android" / "Sdk")
    candidates.extend([
        home / "Android" / "Sdk",
        home / "Library" / "Android" / "sdk",
        Path("/usr/lib/android-sdk"),
        Path("C:/Android/Sdk"),
    ])
    for candidate in candidates:
        if (candidate / "platforms").is_dir():
            return candidate
    raise SystemExit(
        "Android SDK not found. Set ANDROID_HOME or install the SDK."
    )


def version_key(path: Path) -> tuple:
    return tuple(int(part) for part in re.findall(r"\d+", path.name))


def find_exe(directory: Path, name: str) -> str:
    for suffix in (".exe", ".bat", ".cmd", ""):
        candidate = directory / (name + suffix)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if found:
        return found
    raise SystemExit(f"Required tool not found: {name}")


def jdk_tool(name: str) -> str:
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        suffix = ".exe" if os.name == "nt" else ""
        candidate = Path(java_home) / "bin" / (name + suffix)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"JDK tool not found: {name}")
    return found


def pick_build_tools(sdk: Path) -> Path:
    tools_dir = sdk / "build-tools"
    if not tools_dir.is_dir():
        raise SystemExit(f"No build-tools in {tools_dir}")
    versions = sorted(
        (item for item in tools_dir.iterdir() if item.is_dir()),
        key=version_key,
        reverse=True,
    )
    for version in versions:
        if all(
            any((version / (tool + suffix)).is_file()
                for suffix in (".exe", ".bat", ".cmd", ""))
            for tool in REQUIRED_TOOLS
        ):
            return version
    raise SystemExit("No usable Android build-tools installation found.")


def pick_platform(sdk: Path) -> Path:
    platforms = sdk / "platforms"
    versions = sorted(
        (item for item in platforms.iterdir()
         if item.is_dir() and item.name.startswith("android-")),
        key=version_key,
        reverse=True,
    )
    for version in versions:
        android_jar = version / "android.jar"
        parsed = version_key(version)
        if android_jar.is_file() and parsed and parsed[0] >= TARGET_SDK:
            return android_jar
    raise SystemExit(f"Need an Android platform {TARGET_SDK} or newer.")


def run(command: list) -> None:
    display = " ".join(str(part) for part in command)
    print(f"+ {display}")
    subprocess.run([str(part) for part in command], check=True)


def run_java(jar: Path, main_class: str, arguments: list) -> None:
    if not jar.is_file():
        raise SystemExit(f"Missing {jar}")
    run([jdk_tool("java"), "-cp", str(jar), main_class, *arguments])


def clean(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def source_files() -> list:
    return sorted((ROOT / "src").rglob("*.java"))


def test_proxy() -> None:
    out = ROOT / "build" / "test-classes"
    clean(out)
    out.mkdir(parents=True)
    sources = [
        ROOT / "src" / "com" / "devuspk" / "linkbridge" / "ProxyServer.java",
        ROOT / "test" / "com" / "devuspk" / "linkbridge" / "ProxyServerTest.java",
    ]
    print("Compiling proxy tests...")
    run([jdk_tool("javac"), "--release", "8", "-d", str(out), *sources])
    run([jdk_tool("java"), "-cp", str(out),
         "com.devuspk.linkbridge.ProxyServerTest"])


def build() -> Path:
    sdk = sdk_root()
    build_tools = pick_build_tools(sdk)
    android_jar = pick_platform(sdk)
    print(f"SDK: {sdk}")
    print(f"build-tools: {build_tools.name}")
    print(f"platform: {android_jar.parent.name}")

    build_dir = ROOT / "build"
    clean(build_dir)
    gen_dir = build_dir / "gen"
    classes_dir = build_dir / "classes"
    dex_dir = build_dir / "dex"
    for directory in (gen_dir, classes_dir, dex_dir):
        directory.mkdir(parents=True)

    aapt2 = find_exe(build_tools, "aapt2")
    zipalign = find_exe(build_tools, "zipalign")
    d8_jar = build_tools / "lib" / "d8.jar"
    signer_jar = build_tools / "lib" / "apksigner.jar"

    resources = build_dir / "resources.zip"
    print("Compiling resources...")
    run([aapt2, "compile", "--dir", str(ROOT / "res"), "-o", str(resources)])

    unsigned = build_dir / "app-unsigned.apk"
    print("Linking resources...")
    run([
        aapt2, "link",
        "-o", str(unsigned),
        "-I", str(android_jar),
        "--manifest", str(ROOT / "AndroidManifest.xml"),
        "--java", str(gen_dir),
        "--min-sdk-version", str(MIN_SDK),
        "--target-sdk-version", str(TARGET_SDK),
        "--version-code", str(VERSION_CODE),
        "--version-name", VERSION_NAME,
        str(resources),
    ])

    print("Compiling Java sources...")
    java_sources = source_files() + sorted(gen_dir.rglob("*.java"))
    run([
        jdk_tool("javac"), "--release", "8",
        "-classpath", str(android_jar),
        "-d", str(classes_dir),
        *java_sources,
    ])

    classes_jar = build_dir / "classes.jar"
    run([jdk_tool("jar"), "cf", str(classes_jar), "-C", str(classes_dir), "."])

    print("Converting to dex...")
    run_java(d8_jar, "com.android.tools.r8.D8", [
        "--lib", str(android_jar),
        "--min-api", str(MIN_SDK),
        "--output", str(dex_dir),
        str(classes_jar),
    ])

    dex = dex_dir / "classes.dex"
    if not dex.is_file():
        raise SystemExit("d8 did not produce classes.dex")
    with zipfile.ZipFile(unsigned, "a", zipfile.ZIP_DEFLATED) as archive:
        archive.write(dex, "classes.dex")

    aligned = build_dir / "app-aligned.apk"
    print("Aligning...")
    run([zipalign, "-f", "4", str(unsigned), str(aligned)])

    keystore = ROOT / ".debug.keystore"
    if not keystore.is_file():
        print("Creating debug keystore...")
        run([
            jdk_tool("keytool"), "-genkeypair",
            "-keystore", str(keystore),
            "-storepass", "android",
            "-keypass", "android",
            "-alias", "androiddebugkey",
            "-keyalg", "RSA",
            "-keysize", "2048",
            "-validity", "10000",
            "-dname", "CN=Android Debug,O=Android,C=US",
        ])

    dist = REPO / "dist"
    dist.mkdir(exist_ok=True)
    output = dist / f"LinkBridge-{VERSION_NAME}-android.apk"
    if output.exists():
        output.unlink()
    print("Signing...")
    run_java(signer_jar, "com.android.apksigner.ApkSignerTool", [
        "sign",
        "--ks", str(keystore),
        "--ks-pass", "pass:android",
        "--key-pass", "pass:android",
        "--ks-key-alias", "androiddebugkey",
        "--out", str(output),
        str(aligned),
    ])
    run_java(signer_jar, "com.android.apksigner.ApkSignerTool", [
        "verify", str(output),
    ])

    with zipfile.ZipFile(output) as archive:
        if "classes.dex" not in archive.namelist():
            raise SystemExit("APK is missing classes.dex")

    size = output.stat().st_size
    print(f"Built {output} ({size} bytes)")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test", action="store_true",
                        help="run the desktop proxy tests only")
    parser.add_argument("--skip-tests", action="store_true",
                        help="skip the desktop proxy tests before building")
    args = parser.parse_args()

    if args.test:
        test_proxy()
        return 0

    if not args.skip_tests:
        test_proxy()
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
