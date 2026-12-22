#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Replay a Chromium 156 final link with one explicitly pinned libc++ archive."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def response(original, archive, output):
    # This profile has one quoted argument per line. Keep the original order,
    # including the positions of libc++abi and libunwind.
    lines = original.splitlines()
    if lines.count('"-lc++"') != 1 or lines.count('"-o"') != 1:
        raise ValueError("expected one -lc++ and one -o")
    pos = lines.index('"-o"') + 1
    if pos >= len(lines) or not lines[pos].endswith('/native.elf"'):
        raise ValueError("expected native.elf as output")
    for path in (archive, output):
        if not path.is_absolute() or any(c in str(path) for c in '"\r\n\\'):
            raise ValueError("invalid response file path")
    lines[lines.index('"-lc++"')] = f'"{archive}"'
    lines[pos] = f'"{output}"'
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("link-dir", "response", "archive", "out", "lld"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    archive = args.archive.resolve(strict=True)
    if digest(archive) != args.sha256:
        parser.error("libc++ SHA-256 mismatch")
    out = args.out.resolve()
    elf = out / "native.elf"
    library = out / "cef-blink.library"
    rsp = out / "final.rsp"
    contents = response(args.response.read_text(), archive, elf)
    out.mkdir(parents=True, exist_ok=False)
    rsp.write_text(contents)
    trace = out / "link.log"
    symbol = "_ZNSt3__119__shared_mutex_baseC1Ev"
    with trace.open("w") as log:
        subprocess.run([args.lld.absolute(), "--trace-symbol=" + symbol,
                        "@" + str(rsp)], cwd=args.link_dir, stdout=log,
                       stderr=subprocess.STDOUT, check=True)
    if not any(str(archive) in line and "definition of " + symbol in line
               and "lazy definition" not in line for line in trace.read_text().splitlines()):
        raise RuntimeError("linker did not select the supplied shared_mutex constructor")
    if digest(archive) != args.sha256:
        raise RuntimeError("archive changed during link")
    with (out / "pack.log").open("w") as log:
        subprocess.run([sys.executable, Path(__file__).with_name("pack_arm64.py"),
                        elf, library], stdout=log, stderr=subprocess.STDOUT, check=True)
    receipt = {str(p): digest(p) for p in (args.response, rsp, archive, elf, library)}
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(receipt[str(library)], library)


if __name__ == "__main__":
    main()
