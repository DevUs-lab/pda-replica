from __future__ import annotations

import struct
import unittest
from pathlib import Path

import linkbridge
from linkbridge import __developer__, __product__, __publisher__, __support_email__, __version__

ASSETS = Path(linkbridge.__file__).resolve().parent / "assets"


class MetadataTests(unittest.TestCase):
    def test_product_metadata(self) -> None:
        self.assertEqual(__product__, "LinkBridge")
        self.assertEqual(__publisher__, "DevUsPK")
        self.assertEqual(__developer__, "Umair Saeed")
        self.assertEqual(__support_email__, "umairdevus@gmail.com")
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")

    def test_icon_assets(self) -> None:
        for size in (16, 24, 32, 48, 64, 128, 256, 512):
            path = ASSETS / f"linkbridge-{size}.png"
            self.assertTrue(path.is_file(), f"missing {path.name}")
            with path.open("rb") as handle:
                header = handle.read(24)
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            width, height = struct.unpack(">II", header[16:24])
            self.assertEqual((width, height), (size, size))


if __name__ == "__main__":
    unittest.main()
