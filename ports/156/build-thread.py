#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Build a V8 platform probe in an independent GN directory."""
import argparse
import os
from pathlib import Path
import shlex
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--link-sdk", type=Path, help="override Developer only at final link")
parser.add_argument("--link-tools", type=Path, help="tools matching --link-sdk")
args = parser.parse_args()
if bool(args.link_sdk) != bool(args.link_tools):
    parser.error("use --link-sdk and --link-tools together")
here = Path(__file__).resolve().parent
work = Path.cwd()
sdk, llvm, tools = (Path(os.environ[key]).resolve() for key in ("SDK", "LLVM", "TOOLS"))
link_sdk = args.link_sdk.resolve(strict=True) if args.link_sdk else sdk
link_tools = args.link_tools.resolve(strict=True) if args.link_tools else tools
print("Compile SDK", sdk, "link SDK", link_sdk, flush=True)
src = work / "src"
out = src / "out/thread-arm64"
out.mkdir(exist_ok=True)
gn_args = (src / "out/v8-arm64/args.gn").read_bytes()
if (out / "args.gn").exists() and (out / "args.gn").read_bytes() != gn_args:
    raise SystemExit("Existing thread build uses different GN arguments")
(out / "args.gn").write_bytes(gn_args)
root = "//v8:v8_monolith"
subprocess.run([os.environ["GN"], "gen", "out/thread-arm64", "--root-target=" + root,
                "--root-pattern=" + root], cwd=src, check=True)
rule = next(line for line in (out / "obj/v8/v8_monolith.ninja").open()
            if line.startswith("build obj/v8/libv8_monolith.a:"))
absl = [p for p in rule.split() if p.startswith("obj/third_party/abseil-cpp/")
        and p.endswith(".o")]
if not absl:
    raise SystemExit("Missing Abseil targets in the V8 graph")
base = "obj/v8/libv8_libbase.a"
subprocess.run(["ninja", "-j", os.environ.get("JOBS", "3"), base, *absl],
               cwd=out, check=True)
cmd = shlex.split(subprocess.check_output(
    ["ninja", "-t", "commands", "-s", "obj/v8/v8_libbase/platform-aros.o"],
    cwd=out, text=True))
compiler = str(llvm / "bin/clang++")
if (cmd[0] != compiler or "--target=aarch64-unknown-aros" not in cmd or
        "--sysroot=" + str(sdk) not in cmd):
    raise SystemExit("Unexpected compiler or target")
cmd[cmd.index("-o") + 1] = "thread.o"
cmd[cmd.index("-MF") + 1] = "thread.d"
cmd[cmd.index("-c") + 1] = str(here / "probes/thread.cc")
subprocess.run(cmd, cwd=out, check=True)
subprocess.run([llvm / "bin/llvm-ar", "rcs", "libabsl.a", *absl], cwd=out, check=True)
subprocess.run([compiler, "--target=aarch64-unknown-aros", "--sysroot=" + str(link_sdk),
                "-B" + str(link_tools), "-nix", "-Wl,--force-group-allocation",
                "-Wl,-T," + str(src / "build/toolchain/aros/aros-relocatable.lds"), "-mcmodel=large", "-fno-pic", "-fno-pie",
                "thread.o", base, "libabsl.a", "-lpthread", "-ldebug", "-o", "thread"],
               cwd=out, check=True)
print(out / "thread")
