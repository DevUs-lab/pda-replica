"""Tests for adb discovery and device selection that do not need a phone."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from linkbridge import transport


class FindAdbTests(unittest.TestCase):
    def setUp(self) -> None:
        self._roots = transport._bundled_roots
        self._which = transport.shutil.which
        transport.shutil.which = lambda name: None

    def tearDown(self) -> None:
        transport._bundled_roots = self._roots
        transport.shutil.which = self._which

    def test_explicit_environment_override_wins(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            adb = Path(tmp) / "adb.exe"
            adb.write_text("")
            with mock.patch.dict(
                os.environ, {"LINKBRIDGE_ADB": str(adb), "ADB": ""}
            ):
                self.assertEqual(transport.find_adb(), str(adb))

    def test_bundled_platform_tools_is_found(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp) / "platform-tools"
            tools.mkdir()
            adb = tools / transport._adb_filenames()[0]
            adb.write_text("")
            transport._bundled_roots = lambda: [tmp]
            with mock.patch.dict(
                os.environ, {"LINKBRIDGE_ADB": "", "ADB": ""}
            ):
                self.assertEqual(transport.find_adb(), str(adb))

    def test_missing_adb_reports_bundled_hint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            transport._bundled_roots = lambda: [tmp]
            with mock.patch.dict(
                os.environ, {"LINKBRIDGE_ADB": "", "ADB": ""}
            ):
                with self.assertRaises(transport.TransportError) as raised:
                    transport.find_adb()
        self.assertIn("platform-tools", str(raised.exception))


class DeviceParsingTests(unittest.TestCase):
    def setUp(self) -> None:
        self._run = transport._run_adb

    def tearDown(self) -> None:
        transport._run_adb = self._run

    def test_server_chatter_is_ignored(self) -> None:
        transport._run_adb = lambda adb, args: (
            "List of devices attached\n"
            "* daemon started successfully\n"
            "SERIAL1\tdevice product:x model:Pixel_7 device:y\n"
            "SERIAL2\tunauthorized\n"
        )
        devices = transport.list_devices("adb")
        self.assertEqual([d.serial for d in devices], ["SERIAL1", "SERIAL2"])
        self.assertEqual(devices[0].model, "Pixel 7")

    def test_unauthorized_device_gets_a_clear_message(self) -> None:
        devices = [transport.AdbDevice("SERIAL", "unauthorized")]
        with self.assertRaises(transport.TransportError) as raised:
            transport.pick_device(devices)
        self.assertIn("Allow", str(raised.exception))

    def test_online_device_is_selected(self) -> None:
        devices = [
            transport.AdbDevice("OFF", "offline"),
            transport.AdbDevice("ON", "device"),
        ]
        self.assertEqual(transport.pick_device(devices).serial, "ON")


if __name__ == "__main__":
    unittest.main()
