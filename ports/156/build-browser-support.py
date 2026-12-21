#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Build the AROS browser's native support archive in a private Developer SDK."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

from prepare import require, install, WEB, git


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("libcxx", type=Path, help="LLVM release libcxx-20.1.0.src.tar.xz")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    sdk = Path(os.environ["SDK"]).resolve()
    tools = Path(os.environ["LLVM"]).resolve() / "bin"
    web = Path("aros-web").resolve()
    require(git(web, "rev-parse", "HEAD") == WEB, "Unexpected aros-web revision")
    require((sdk.parent / "COMPOSED-BUILD.json").is_file(), "Expected a private SDK copy")
    require(hashlib.sha256(args.libcxx.read_bytes()).hexdigest() ==
            "fb9bdbe74eccb2ec60dec2c66cab8925279904fa423c4caf653841b04998c7f0",
            "Unexpected libc++ release archive")
    flags = ["--target=aarch64-unknown-aros", "--sysroot=" + str(sdk),
             "-mcmodel=large", "-fno-pic", "-fno-pie", "-O2"]
    with tempfile.TemporaryDirectory() as temp:
        out = Path(temp)
        with tarfile.open(args.libcxx) as tar:
            for entry in tar:
                if entry.isfile() and entry.name.startswith("libcxx-20.1.0.src/src/"):
                    tar.extract(entry, path=out, filter="data")
        src = out / "libcxx-20.1.0.src/src"
        # This SDK already provides Ryu. It omits charconv.cpp because the
        # input conversions also require LLVM libc's private parsing headers.
        text = (src / "charconv.cpp").read_text()
        text = text.replace('#include "include/from_chars_floating_point.h"\n', '')
        before, sep, after = text.partition("template <class _Fp>\n__from_chars_result")
        require(sep and before.count("to_chars_result to_chars(") == 9 and
                "__from_chars_floating_point_impl" in after, "Unexpected conversion unit")
        (out / "to_chars.cpp").write_text(before + "_LIBCPP_END_NAMESPACE_STD\n")
        objects = []
        for name in ("aros_env_glue", "aros_fs_glue", "aros_net_glue", "aros_process_glue",
                     "aros_sync_glue", "aros_thread_glue", "library_args"):
            source = web / "libs/v8/engine/rust" / (name + ".c")
            objects.append(name + ".o")
            subprocess.run([tools / "clang", *flags, "-nix", "-c", source, "-o", objects[-1]],
                           cwd=out, check=True)
        objects.append("charconv.o")
        subprocess.run([tools / "clang++", *flags, "-std=c++23", "-D_LIBCPP_BUILDING_LIBRARY",
                        "-I", src, "-I", src / "include", "-c", "to_chars.cpp", "-o", objects[-1]],
                       cwd=out, check=True)
        name = "libpomaros_browser.a"
        subprocess.run([tools / "llvm-ar", "rcsD", name, *objects], cwd=out, check=True)
        install(sdk / "lib" / name, (out / name).read_bytes(), args.check)
        print(name, hashlib.sha256((out / name).read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
