# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "ports/156/relink-libcxx.py"
response = runpy.run_path(str(TOOL))["response"]
ORIGINAL = '"-L/sdk"\n"-lc++"\n"-lc++abi"\n"-lunwind"\n"-o"\n"/old/native.elf"\n'


class Relink(unittest.TestCase):
    def test_only_archive_and_output_change(self):
        new = response(ORIGINAL, Path("/new lib/libc++.a"), Path("/new/native.elf"))
        self.assertEqual(new, ORIGINAL.replace('"-lc++"', '"/new lib/libc++.a"')
                         .replace("/old/", "/new/"))

    def test_ambiguous_or_unrecognised_profile(self):
        for text in (ORIGINAL * 2, ORIGINAL.replace('"-lc++"', ''),
                     ORIGINAL.replace("native.elf", "other.elf"), ORIGINAL + '"-o"\n'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                response(text, Path("/lib.a"), Path("/out"))

    def test_invalid_archive_path(self):
        for name in ('/lib"file.a', '/lib\nfile.a', 'relative.a'):
            with self.assertRaises(ValueError):
                response(ORIGINAL, Path(name), Path("/out"))

    def test_hash_and_output_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "libc++.a"
            archive.write_bytes(b"test")
            rsp = root / "original.rsp"
            rsp.write_text(ORIGINAL)
            out = root / "new"
            cmd = [sys.executable, TOOL, "--link-dir", root, "--archive", archive,
                   "--out", out, "--lld", root / "unused", "--response", rsp, "--sha256"]
            bad = subprocess.run(cmd + ["0" * 64], capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn(b"SHA-256 mismatch", bad.stderr)
            self.assertFalse(out.exists())
            out.mkdir()
            existing = subprocess.run(cmd + [hashlib.sha256(b"test").hexdigest()], capture_output=True)
            self.assertNotEqual(existing.returncode, 0)
            self.assertEqual(list(out.iterdir()), [])
            self.assertEqual(rsp.read_text(), ORIGINAL)
