# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Check the restricted AArch64 weak TLS initializer rewrite on a small ELF."""

import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ports/156"))
import pack_arm64
import pack_v8
from pack_arm64 import REL, SH, SYM


def fixture(symbol=b"_ZTHtest", second=312, binding=32):
    buf = bytearray(512)
    buf[:9] = b"\x7fELF\x02\x01\x01\x0f\x01"
    struct.pack_into("<HH", buf, 16, 1, 183)
    struct.pack_into("<Q", buf, 40, 512)
    struct.pack_into("<HH", buf, 58, 64, 6)
    SYM.pack_into(buf, 88, 0, 3, 0, 1, 0, 0)
    SYM.pack_into(buf, 112, 1, binding, 0, 0, 0, 0)
    buf[161 : 161 + len(symbol)] = symbol
    REL.pack_into(buf, 192, 0, (2 << 32) | 311, 0)
    REL.pack_into(buf, 216, 4, (2 << 32) | second, 0)
    buf.extend(bytes(64))
    buf.extend(SH.pack(0, 8, 3, 0, 256, 9, 0, 0, 8, 0))
    buf.extend(SH.pack(0, 2, 0, 0, 64, 72, 3, 2, 8, 24))
    buf.extend(SH.pack(0, 3, 0, 0, 160, 32, 0, 0, 1, 0))
    buf.extend(SH.pack(0, 4, 64, 0, 192, 48, 2, 5, 8, 24))
    buf.extend(SH.pack(0, 1, 6, 0, 256, 8, 0, 0, 4, 0))
    return buf


class NativePack(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "input"
        self.output = Path(tmp.name) / "output"

    def test_optional_initializer_uses_aligned_bss(self):
        self.source.write_bytes(fixture())
        pack_v8.package(self.source, self.output)
        image = self.output.read_bytes()
        self.assertEqual(self.source.read_bytes(), fixture())
        self.assertEqual(SH.unpack_from(image, 576)[5], 24)
        self.assertEqual(REL.unpack_from(image, 192), (0, (1 << 32) | 275, 16))
        self.assertEqual(REL.unpack_from(image, 216), (4, (1 << 32) | 286, 16))

    def test_reject_other_got_and_incomplete_pairs(self):
        for buf in [fixture(b"ordinary"), fixture(second=311), fixture(binding=16)]:
            self.source.write_bytes(buf)
            with self.assertRaises(ValueError):
                pack_v8.package(self.source, self.output)
            self.assertFalse(self.output.exists())

    def test_browser_requires_final_link(self):
        self.source.write_bytes(fixture())
        with self.assertRaisesRegex(ValueError, "ET_EXEC"):
            pack_arm64.package(self.source, self.output)
        self.assertFalse(self.output.exists())
