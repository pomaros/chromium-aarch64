#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Compile one isolated PartitionAlloc experiment with the prepared 156 flags."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

from prepare import require

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("build", type=Path, help="new directory outside src/")
build = parser.parse_args().build.resolve()
src = Path("src").resolve(strict=True)
out = src / "out/chrome-arm64"
port = Path(__file__).resolve().parent
llvm = Path(os.environ["LLVM"]).resolve(strict=True) / "bin"
sdk = Path(os.environ["SDK"]).resolve(strict=True)
base = Path("base/allocator/partition_allocator/src")
header = base / "partition_alloc/page_allocator_internals_aros.h"
source = base / "partition_alloc/page_allocator.cc"
target = Path("obj") / base / "partition_alloc/allocator_core/page_allocator.o"
patch = port / "pa-exec-probe.patch"
flags = shlex.split(subprocess.check_output(
    ["ninja", "-t", "commands", "-s", target], cwd=out, text=True))
require(Path(flags[0]).resolve() == (llvm / "clang++").resolve()
        and flags[-4:] == ["-c", "../../" + str(source), "-o", str(target)]
        and "--target=aarch64-unknown-aros" in flags and "--sysroot=" + str(sdk) in flags,
        "unexpected PartitionAlloc command")
require(not build.is_relative_to(src), "keep the probe outside prepared sources")
build.mkdir(parents=True)
# Apply the experiment on a temporary copy. An extra include directory
# overrides only this header for this translation unit.
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / header
    copy.parent.mkdir(parents=True)
    copy.write_bytes((src / header).read_bytes())
    subprocess.run(["git", "apply", "--check", patch], cwd=tmp, check=True)
    subprocess.run(["git", "apply", patch], cwd=tmp, check=True)
    patched = build / header
    patched.parent.mkdir(parents=True)
    patched.write_bytes(copy.read_bytes())
skip = {"-Wno-stringop-overread", "-Wno-uninitialized-const-pointer",
        "-Wno-unused-but-set-global", "-Wno-unsafe-buffer-usage-in-static-sized-array"}
flags = [a for a in flags if a not in skip and not a.startswith("--warning-suppression-mappings=")]
flags[flags.index("-MF")+1] = str(build / "page_allocator.d")
obj = build / "page_allocator.o"
flags[-1] = str(obj)
subprocess.run([flags[0], "-I", build / base, "-Werror", "-Wno-error=missing-field-initializers", *flags[1:]], cwd=out, check=True)
symbols = subprocess.check_output([llvm / "llvm-nm", obj], text=True)
require(" T ArosPaSkippedBytes\n" in symbols, "missing probe override")
receipt = {str(f): hashlib.sha256(f.read_bytes()).hexdigest()
           for f in [src / source, src / header, out / target, patch, patched, obj]}
(build / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
print("allocator probe", receipt[str(obj)])
