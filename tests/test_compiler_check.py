# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "ports/156/prepare.py"
prepare = runpy.run_path(str(TOOL))
static_tables, require, warn = (prepare[name] for name in ("static_tables", "require", "warn"))
WRONG = "@table = constant [1 x %struct.E] [%struct.E { ptr @ref }]"
RIGHT = "@table = global [1 x %struct.E] zeroinitializer"


class CompilerCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.compiler = Path(temp.name) / "clang++"

    def script(self, body, mode=0o755):
        self.compiler.write_text("#!/bin/sh\n" + body + "\n")
        self.compiler.chmod(mode)

    def check(self, verdict):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            static_tables(self.compiler, verdict)
        return errors.getvalue()

    def test_probe_is_compiled_as_the_browser_is(self):
        self.script('echo "$@" >"$0.args"; echo \'' + RIGHT + "'")
        self.assertEqual(self.check(require), "")
        self.assertEqual(Path(str(self.compiler) + ".args").read_text().split(),
                         ["--target=aarch64-unknown-aros", "-std=c++23", "-O1", "-S",
                          "-emit-llvm", "-o", "-", str(TOOL.parent / "probes/clang-p2280.cpp")])

    def test_defect_is_a_warning_and_the_build_continues(self):
        self.script("echo '" + WRONG + "'")
        text = self.check(warn)
        self.assertTrue(text.startswith("WARNING: " + str(self.compiler)))
        for part in ("blink-*.patch", "eleven", "clang-20.1.0-p2280-static-init.diff",
                     "The build continues."):
            self.assertIn(part, text)

    def test_defect_stops_the_build_with_require(self):
        self.script("echo '" + WRONG + "'")
        with self.assertRaises(SystemExit) as stop:
            self.check(require)
        self.assertIn("static table defect", str(stop.exception))

    def test_compiler_that_fails_or_prints_no_table(self):
        for body in ("echo 'no target' >&2; exit 1", "echo 'ptr @ref }'", "true"):
            self.script(body)
            with self.subTest(body=body), self.assertRaises(SystemExit) as stop:
                self.check(warn)
            self.assertIn("cannot compile", str(stop.exception))

    def test_compiler_that_cannot_be_run(self):
        self.script("true", 0o644)
        with self.assertRaises(SystemExit) as stop:
            self.check(warn)
        self.assertIn("cannot be run", str(stop.exception))
        self.compiler.write_bytes(b"\x7fELF not a program for this host")
        self.compiler.chmod(0o755)
        with self.assertRaises(SystemExit) as stop:
            self.check(warn)
        self.assertIn("cannot be run", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
