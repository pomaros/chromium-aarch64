#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Build a direct engine smoke test with the matching V8 GN configuration."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compile-only", action="store_true")
parser.add_argument("--link-sdk", type=Path, help="override Developer only at final link")
parser.add_argument("--link-tools", type=Path, help="tools matching --link-sdk")
args = parser.parse_args()
if bool(args.link_sdk) != bool(args.link_tools):
    parser.error("use --link-sdk and --link-tools together")
here = Path(__file__).resolve().parent
sdk, llvm, tools = (Path(os.environ[key]).resolve() for key in ("SDK", "LLVM", "TOOLS"))
link_sdk = args.link_sdk.resolve(strict=True) if args.link_sdk else sdk
link_tools = args.link_tools.resolve(strict=True) if args.link_tools else tools
print("Compile SDK", sdk, "link SDK", link_sdk, flush=True)
work = Path.cwd()
gn = work / "src/out/v8-arm64"
out = work / "probes"
out.mkdir(exist_ok=True)
cmd = shlex.split(subprocess.check_output(
    ["ninja", "-t", "commands", "-s", "obj/v8/v8_libplatform/default-platform.o"],
    cwd=gn, text=True))
if (cmd[0] != str(llvm / "bin/clang++") or "--target=aarch64-unknown-aros" not in cmd
        or "--sysroot=" + str(sdk) not in cmd):
    raise SystemExit("Unexpected compiler or target")
cmd[cmd.index("-o") + 1] = str(out / "javascript.o")
cmd[cmd.index("-MF") + 1] = str(out / "javascript.d")
cmd[cmd.index("-c") + 1] = str(here / "probes/javascript.cc")
subprocess.run(cmd, cwd=gn, check=True)
flags = ["--target=aarch64-unknown-aros", "--sysroot=" + str(sdk),
         "-mcmodel=large", "-fno-pic", "-fno-pie"]
subprocess.run([llvm / "bin/clang", *flags, "-O2", "-c",
                "aros-web/libs/v8/engine/platform-context-aros.c",
                "-o", out / "context.o"], check=True)
if not args.compile_only:
    monolith = gn / "obj/v8/libv8_monolith.a"
    if not monolith.is_file():
        raise SystemExit("Build v8_monolith first")
    # Temporal pulls in the native Rust standard library. Match the glue
    # built by the pinned aros-web/libs/v8/mmakefile.src.
    glue = []
    for name in ("aros_env_glue", "aros_fs_glue", "aros_net_glue",
                 "aros_process_glue", "aros_sync_glue", "aros_thread_glue",
                 "library_args"):
        source = work / "aros-web/libs/v8/engine/rust" / (name + ".c")
        obj = out / (name + ".o")
        subprocess.run([llvm / "bin/clang", *flags, "-O2", "-nix",
                        "-c", source, "-o", obj], check=True)
        glue.append(obj)
    rust = out / "v8-rust.rsp"
    subprocess.run([sys.executable, "aros-web/build/v8-rust-libraries.py", gn, rust],
                   check=True)
    flags[1] = "--sysroot=" + str(link_sdk)
    subprocess.run([cmd[0], *flags, "-B" + str(link_tools), "-nix",
                    "-Wl,--force-group-allocation",
                    "-Wl,-T,src/build/toolchain/aros/aros-relocatable.lds", out / "javascript.o",
                    out / "context.o", *glue, monolith, "-Wl,@" + str(rust),
                    "-lpthread", "-ldebug", "-lm", "-o", out / "javascript"],
                   check=True)
