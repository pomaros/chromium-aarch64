#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Build the pinned ARM64 LinuxSO client and its native probes outside the OS tree."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess

HERE = Path(__file__).resolve().parent
REPLAY = "3bf6631858f8fcbb4afcbc5f07d157077d216431e986091f955ca00a86b42e3d"


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True)


def verify(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(f"Unexpected digest for {path}")


def prepare(queue, work):
    replay = queue / "evidence/arm-parity-20261219/publication-os-replay-result.json"
    verify(replay, REPLAY)
    hashes = json.loads(replay.read_bytes())["file_sha256"]
    patches = ("evidence/linuxso270/master-linuxso.patch",
               "evidence/widevine693/linuxso-mapping.patch",
               "aros/aarch64-linuxso/0001-existing-loader-prerequisites.patch",
               "aros/aarch64-linuxso/0002-aarch64-native-loader.patch")
    work.mkdir(parents=True)
    run("git", "init", "--quiet", cwd=work)
    for patch in patches:
        run("git", "apply", "--include=compiler/linuxso/**", queue / patch, cwd=work)
    src = work / "compiler/linuxso"
    expected = {work / p for p in hashes if p.startswith("compiler/linuxso/")}
    if expected != {p for p in src.rglob("*") if p.is_file()}:
        raise SystemExit("Unexpected LinuxSO source list")
    for path in expected:
        verify(path, hashes[path.relative_to(work).as_posix()])
    print(f"Verified {len(expected)} upstream LinuxSO files", flush=True)
    for patch in ("probe", "clang", "llvm", "wx", "dos", "glibc-data", "glibc-calls", "relr", "random",
                  "irelative", "reserve", "window"):
        run("git", "apply", HERE / f"linuxso-{patch}.patch", cwd=work)
    return src


def make_wx_fixture(out):
    """Mark the executable PT_LOAD of our own raw fixture writable for reject."""
    data = bytearray((out / "raw.so").read_bytes())
    offset, = struct.unpack_from("<Q", data, 32)
    stride, count = struct.unpack_from("<HH", data, 54)
    for index in range(count):
        pos = offset + index * stride
        kind, flags = struct.unpack_from("<II", data, pos)
        if kind == 1 and flags & 1:
            struct.pack_into("<I", data, pos + 4, flags | 2)
            (out / "wx.so").write_bytes(data)
            return
    raise SystemExit("Missing executable PT_LOAD in raw fixture")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new output directory")
    parser.add_argument("--glibc", type=Path, help="Chromium Linux ARM64 sysroot")
    parser.add_argument("--musl", type=Path, help="LinuxHost served musl sysroot")
    parser.add_argument("--no-page-protect", action="store_true",
                        help="for a kernel without a page protection call, such as the Raspberry Pi's")
    a = parser.parse_args()
    out = a.out.resolve()
    sdk, tools, llvm = (Path(os.environ[k]).resolve(strict=True) for k in ("SDK", "TOOLS", "LLVM"))
    src = prepare(Path.cwd() / "queues/upgrade/156", out)
    cc = llvm / "bin/clang"
    flags = [cc, "--target=aarch64-unknown-aros", f"--sysroot={sdk}", f"-B{tools}",
             "-O2", "-mcmodel=large", "-fno-pic", "-fno-pie", "-mno-outline-atomics",
             "-nix", f"-I{src}", "-DLSO_LLVM_UNWIND", "-Wno-pointer-sign"]
    if not a.no_page_protect:
        flags.append("-DLSO_PAGE_PROTECT")
    objects = []
    for path in [src / "lso_aarch64.S", *sorted(src.glob("lso_*.c"))]:
        obj = out / (path.stem + ".o")
        extra = ["-mgeneral-regs-only"] if path.name == "lso_syscall.c" else []
        run(*flags, *extra, "-c", path, "-o", obj)
        objects.append(obj)
    run(llvm / "bin/llvm-ar", "rcsD", out / "liblinuxso.a", *objects)
    for name in ("probe", "concurrent", "reject"):
        run(*flags, src / f"tests/{name}.c", out / "liblinuxso.a", "-lpthread",
            llvm / "lib/libunwind.a", "-o", out / name)

    run(*flags, src / "linuxso_cli.c", out / "liblinuxso.a", "-lpthread",
        llvm / "lib/libunwind.a", "-o", out / "LinuxSO")

    linux = [cc, "-O2", "-nostdlib", "-fuse-ld=lld", f"-B{llvm}/bin", "-Wl,-z,max-page-size=4096"]
    so = [*linux, "--target=aarch64-linux-gnu", "-shared", "-fPIC", "-fno-stack-protector"]
    for path in ("raw.S", "tls-only.c", "missing.c"):
        run(*so, "-Wl,--hash-style=gnu", src / "tests" / path, "-o", out / (Path(path).stem + ".so"))
    for name in ("glibc-data", "glibc-calls", "random"):
        run(*linux, "--target=aarch64-linux-gnu", "-shared", "-fPIC",
            "-fstack-protector-all", "-fno-builtin", "-Wl,--hash-style=gnu",
            HERE / f"probes/linuxso-{name}.c", "-o", out / f"{name}.so")
    run(*so, "-Wl,--hash-style=gnu,--pack-dyn-relocs=relr",
        HERE / "probes/linuxso-relr.c", "-o", out / "relr.so")
    make_wx_fixture(out)
    if a.glibc:
        for style in ("gnu", "sysv"):
            run(*so, f"--sysroot={a.glibc}", "-isystem", a.glibc / "usr/include/aarch64-linux-gnu",
                f"-Wl,--hash-style={style}", src / "tests/module.c", "-o", out / f"{style}.so")
    if a.musl:
        lib = a.musl / "lib"
        run(*linux, "--target=aarch64-linux-musl", f"--sysroot={a.musl}", "-static",
            lib / "crt1.o", lib / "crti.o", HERE / "probes/linuxhost.c", lib / "libc.a",
            lib / "libclang_rt.builtins.a", lib / "crtn.o", "-o", out / "musl-host")
    print(f"Built {out}/liblinuxso.a and probes. SDK unchanged.")


if __name__ == "__main__":
    main()
