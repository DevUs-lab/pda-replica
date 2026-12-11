"""Tests for the one-click flow that do not need a phone."""

from __future__ import annotations

import unittest
import zipfile
from pathlib import Path

from linkbridge import session, transport
from linkbridge.session import OFF, ON, Session

ASSETS = Path(__file__).resolve().parent.parent / "linkbridge" / "assets"


class CompanionTransportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = []
        self._original = transport._run_adb

    def tearDown(self) -> None:
        transport._run_adb = self._original

    def _record(self, output: str = "") -> None:
        def fake(adb: str, args) -> str:
            self.calls.append(list(args))
            return output

        transport._run_adb = fake

    def test_version_is_read_from_dumpsys(self) -> None:
        self._record(
            "Packages:\n  Package [com.devuspk.linkbridge] (abc):\n"
            "    versionName=0.2.0\n"
        )
        self.assertEqual(transport.companion_version("adb", "S1"), "0.2.0")
        self.assertEqual(self.calls[0][:3], ["-s", "S1", "shell"])

    def test_missing_package_returns_none(self) -> None:
        self._record("Unable to find package: com.devuspk.linkbridge\n")

        def failing(adb: str, args) -> str:
            raise transport.TransportError("unknown package")

        transport._run_adb = failing
        self.assertIsNone(transport.companion_version("adb", "S1"))

    def test_start_and_stop_use_the_invisible_activity(self) -> None:
        self._record()
        transport.launch_companion("adb", "S1", "stop")
        args = self.calls[0]
        self.assertIn(transport.COMPANION_ACTIVITY, args)
        self.assertEqual(args[-2:], [transport.COMPANION_EXTRA, "stop"])


class BundledCompanionTests(unittest.TestCase):
    def test_apk_is_packaged_with_the_desktop_app(self) -> None:
        apk = ASSETS / "linkbridge-android.apk"
        self.assertTrue(apk.is_file(), "the companion APK must ship with the app")
        with zipfile.ZipFile(apk) as archive:
            names = set(archive.namelist())
            self.assertIn("AndroidManifest.xml", names)
            self.assertIn("classes.dex", names)
            manifest = archive.read("AndroidManifest.xml")
        # The manifest is binary XML; names live in the string pool as UTF-16.
        self.assertIn(".AutoStartActivity".encode("utf-16-le"), manifest)


class SessionStateTests(unittest.TestCase):
    def test_toggle_ignored_while_busy(self) -> None:
        instance = Session()
        instance.state = session.CONNECTING
        started = []
        instance.start = lambda: started.append(True)  # type: ignore[assignment]
        status = instance.toggle(wait=False)
        self.assertEqual(status["state"], session.CONNECTING)
        self.assertEqual(started, [])

    def test_start_reports_connecting(self) -> None:
        seen = []
        instance = Session(on_state=lambda state, message: seen.append(state))

        def fake_run() -> None:
            instance._set(ON, "ready")

        instance._run = fake_run  # type: ignore[method-assign]
        instance.start()
        instance.wait(timeout=5)
        self.assertEqual(seen[0], session.CONNECTING)
        self.assertIn(ON, seen)

    def test_status_is_json_friendly(self) -> None:
        instance = Session()
        instance.state = OFF
        status = instance.status()
        self.assertEqual(status["state"], OFF)
        self.assertIn("version", status)


if __name__ == "__main__":
    unittest.main()
