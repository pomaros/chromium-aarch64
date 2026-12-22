# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
import runpy
import shlex
import struct
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "ports/156/relink-v8.py"
module = runpy.run_path(str(TOOL))
command = module["command"]
constructors = module["constructors"]
PREVIEW = """clang version 20.1.0
Target: aarch64-unknown-aros
 "/sdk/tools/collect-aros" "-o" "/old/ordinary.library" "--whole-archive" "/engine/libv8_monolith.a" "--no-whole-archive" "@/engine/rust.rsp" "-lc++" "-lc++abi" "-lunwind"
"""


class ReplayV8(unittest.TestCase):
    def test_only_output_and_archive_change(self):
        old = shlex.split(PREVIEW.splitlines()[-1])
        new = command(PREVIEW, Path("/new lib/libc++.a"), Path("/destination"))
        self.assertEqual(len(old), len(new))
        self.assertEqual([(a, b) for a, b in zip(old, new) if a != b], [
            ("/old/ordinary.library", "/destination/ordinary.library"),
            ("-lc++", "/new lib/libc++.a"),
        ])

    def test_unexpected_profiles(self):
        for text in (PREVIEW * 2, PREVIEW.replace("-lc++", "-lc"),
                     PREVIEW.replace("ordinary.library", "chrome"),
                     PREVIEW.replace('"-lc++"', '"-lc++" "-lc++"'),
                     PREVIEW.replace("libv8_monolith.a", "other.a"),
                     PREVIEW.replace("/sdk/tools/", ""),
                     PREVIEW.replace("collect-aros", "collect-aros-alt")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                command(text, Path("/new.a"), Path("/out"))

    def test_constructor_identity_uses_symbol_extent(self):
        names = [b"_ZNSt3__111timed_mutexC1Ev", b"_ZNSt3__121recursive_timed_mutexC1Ev"]
        data = bytearray(512)
        data[:6] = b"\x7fELF\x02\x01"
        struct.pack_into("<HH", data, 16, 1, 183)
        struct.pack_into("<Q", data, 40, 64)
        struct.pack_into("<HH", data, 58, 64, 4)
        section = struct.Struct("<IIQQQQIIQQ")
        section.pack_into(data, 128, 0, 1, 6, 0, 320, 8, 0, 0, 4, 0)
        section.pack_into(data, 192, 0, 2, 0, 0, 328, 72, 3, 0, 8, 24)
        section.pack_into(data, 256, 0, 3, 0, 0, 400, 112, 0, 0, 1, 0)
        data[320:328] = b"12345678"
        for i, name in enumerate(names):
            index = 1 + 40 * i
            data[400 + index:400 + index + len(name)] = name
            struct.pack_into("<IBBHQQ", data, 352 + 24 * i, index, 18, 0, 1, i * 4, 4)
        self.assertEqual(constructors(bytes(data)), {names[0]: b"1234", names[1]: b"5678"})
        data[325] = ord("X")
        self.assertEqual(constructors(bytes(data))[names[1]], b"5X78")
        struct.pack_into("<Q", data, 392, 6)
        with self.assertRaises(ValueError):
            constructors(bytes(data))
        with self.assertRaises(ValueError):
            constructors(b"not an ELF")
