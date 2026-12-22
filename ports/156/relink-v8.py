#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Replay the resident V8 link from a trusted Clang 20 preview."""

import argparse
import hashlib
import json
import mmap
import struct
import os
from pathlib import Path
import shlex
import subprocess
import tempfile


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def command(preview, archive, directory):
    lines = [shlex.split(line) for line in preview.splitlines()
             if line.lstrip().startswith('"') and "collect-aros" in line]
    if len(lines) != 1:
        raise ValueError("expected one collect-aros command")
    cmd = lines[0]
    if Path(cmd[0]).name != "collect-aros" or not Path(cmd[0]).is_absolute():
        raise ValueError("expected an absolute collect-aros path")
    if cmd.count("-o") != 1 or cmd.count("-lc++") != 1:
        raise ValueError("need one output and one libc++")
    index = cmd.index("-o") + 1
    if index == len(cmd) or Path(cmd[index]).name != "ordinary.library":
        raise ValueError("unexpected resident output")
    if sum(Path(arg).name == "libv8_monolith.a" for arg in cmd) != 1:
        raise ValueError("unexpected V8 monolith input")
    cmd[index] = str(directory / "ordinary.library")
    cmd[cmd.index("-lc++")] = str(archive)
    return cmd


def constructors(data):
    """Read the two leaf constructors from a trusted AArch64 ELF object."""
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (1, 183):
        raise ValueError("expected an AArch64 relocatable file")
    sh = struct.Struct("<IIQQQQIIQQ")
    sym = struct.Struct("<IBBHQQ")
    offset, = struct.unpack_from("<Q", data, 40)
    size, count = struct.unpack_from("<HH", data, 58)
    if size != sh.size:
        raise ValueError("unexpected section layout")
    secs = [sh.unpack_from(data, offset + i * size) for i in range(count)]
    table, = [s for s in secs if s[1] == 2]
    strings = secs[table[6]][4]
    names = {b"_ZNSt3__111timed_mutexC1Ev", b"_ZNSt3__121recursive_timed_mutexC1Ev"}
    found = {}
    for pos in range(table[4], table[4] + table[5], sym.size):
        index, flags, _, section, address, length = sym.unpack_from(data, pos)
        if not section or flags & 15 != 2 or not length:
            continue
        name = data[strings + index:strings + index + 48].split(b"\0", 1)[0]
        if name in names:
            start = secs[section][4] + address
            if address + length > secs[section][5] or name in found:
                raise ValueError("invalid timed mutex definition")
            found[name] = data[start:start + length]
    if set(found) != names:
        raise ValueError("missing libc++ timed mutex constructor")
    return found


def main():
    import pack_v8

    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("preview", "archive", "out"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--ar", type=Path, required=True)
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    if digest(archive) != args.sha256:
        parser.error("libc++ SHA-256 mismatch")
    member = subprocess.check_output([args.ar, "p", archive, "mutex.cpp.obj"])
    expected = constructors(member)
    out = args.out.resolve()
    preview = args.preview.resolve(strict=True)
    cmd = command(preview.read_text(), archive, out)
    out.mkdir(parents=True, exist_ok=False)
    (out / "command.json").write_text(json.dumps(cmd, indent=2) + "\n")
    with tempfile.TemporaryDirectory(dir=out) as temp, (out / "collect.log").open("w") as log:
        subprocess.run(cmd, check=True, cwd=out, stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, TMPDIR=temp, COLLECT_AROS_DEBUG="1"))
    if digest(archive) != args.sha256:
        raise RuntimeError("archive changed during link")
    ordinary = out / "ordinary.library"
    library = out / "v8.library"
    pack_v8.package(ordinary, library)
    with library.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        if constructors(data) != expected:
            raise RuntimeError("packed timed mutex constructors differ from the selected archive")
    receipt = {str(p): digest(p) for p in (preview, archive, ordinary, library)}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(receipt[str(library)], library)


if __name__ == "__main__":
    main()
