#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Link a standalone VideoFrame test with the prepared Chromium 156 objects."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import subprocess
import sys
import tempfile

from prepare import require, git, WEB
import pack_arm64

port = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("build", type=Path, help="a new, isolated output directory")
build = parser.parse_args().build.resolve()
link = runpy.run_path(str(port / "link-native.py"))
out, web, llvm, sdk, tools = (link[k].resolve() for k in ("OUT", "WEBROOT", "LLVM", "SDK", "TOOLS"))
require(git(web, "rev-parse", "HEAD") == WEB, "unexpected aros-web revision")
require(out.name == "chrome-arm64", "use the prepared chrome profile")
target = "obj/media/base/base/video_frame.o"
archive = "obj/cef/libcef.a"
require((out / target).is_file() and (out / archive).is_file(), "missing Chromium objects")
require(not build.is_relative_to(out), "keep the probe outside the Ninja output")
build.mkdir(parents=True)
run = link["run"]
# Only query Ninja. Use the existing media/base configuration for both files.
flags = shlex.split(subprocess.check_output(
    ["ninja", "-t", "commands", "-s", target], cwd=out, text=True))
require(Path(flags[0]).resolve() == (llvm / "bin/clang++").resolve()
        and flags[-4:] == ["-c", "../../media/base/video_frame.cc", "-o", target]
        and "--sysroot=" + str(sdk) in flags and "--target=aarch64-unknown-aros" in flags,
        "unexpected AROS media compiler or SDK")
# Chromium's toolchain config mentions four warnings newer than Clang 20.
skip = {"-Wno-stringop-overread", "-Wno-uninitialized-const-pointer",
        "-Wno-unused-but-set-global", "-Wno-unsafe-buffer-usage-in-static-sized-array"}
flags = [a for a in flags[:-4] if a not in skip and not a.startswith("--warning-suppression-mappings=")]
objects = []
for name in ("nv12_frame", "nv12_roundtrip"):
    flags[flags.index("-MF")+1] = str(build / (name + ".d"))
    obj = build / (name + ".o")
    run([*flags, "-Werror", "-c", port / "probes" / (name + ".cc"), "-o", obj], cwd=out)
    objects.append(obj)

# The CEF thin archive contains tens of thousands of unrelated objects.
# Offer the relevant component groups to LLD as lazy inputs.
prefixes = ("base/", "build/", "components/crash/", "components/viz/common/resources/",
            "crypto/", "gpu/", "media/base/", "skia/", "ui/base/", "ui/display/",
            "ui/events/", "ui/gfx/", "ui/gl/", "ui/latency/", "ui/ozone/", "ui/platform_window/")
prefixes += tuple("third_party/" + name + "/" for name in (
    "abseil-cpp", "angle", "boringssl", "dawn", "freetype", "icu", "libyuv", "perfetto",
    "re2", "rust", "spirv-tools", "vulkan_memory_allocator", "zlib"))
members = subprocess.check_output([llvm / "bin/llvm-ar", "t", out / archive], text=True)
paths = set()
for line in members.splitlines():
    path = Path(os.path.normpath(line))
    if path.is_relative_to(out / "obj") and str(path.relative_to(out / "obj")).startswith(prefixes):
        paths.add(path)
require(out / target in paths, "VideoFrame missing from CEF archive")
inputs, rust = build / "inputs.rsp", build / "rust.rsp"
inputs.write_text("".join(shlex.quote(str(path)) + "\n" for path in sorted(paths)))
run([sys.executable, web / "build/v8-rust-libraries.py", out, rust, archive])
command = [link["CXX"], *link["FLAGS"], "-std=c++23", "-march=armv8-a+crc+simd",
           "-fno-exceptions", "-fno-rtti", "-Wl,--no-relax,--no-dependent-libraries",
           "-o", build / "ordinary", *objects, f"-Wl,--start-lib,@{inputs},--end-lib",
           f"-Wl,@{rust}", "-lvulkan", "-lGL", "-lEGL", "-lpomaros_browser", "-llinuxso",
           "-lpthread", "-latomic", "-ldebug", "-lm", "-lgraphics", "-lcybergraphics",
           "-lintuition", "-loop"]
preview = run([*command, "-###"], cwd=build, stderr=subprocess.PIPE, text=True).stderr
(build / "preview").write_text(preview)
log = build / "collect.log"
with tempfile.TemporaryDirectory(dir=build) as temp:
    with log.open("w") as stream:
        run(command, cwd=build, env=dict(os.environ, COLLECT_AROS_DEBUG="1", TMPDIR=temp),
            stdout=stream, stderr=subprocess.STDOUT)
    match = re.search(r"keeping intermediates: tempoutput=.*? ldscript=(.*?) ldresponse=", log.read_text())
    require(match, "missing collect-aros linker script")
    elf = link["final_link"](build, build, preview, Path(match[1]))
    binary = build / "NV12Roundtrip"
    pack_arm64.package(elf, binary)
receipt = {}
for path in [out / target, *objects, binary]:
    with path.open("rb") as file:
        receipt[path.name] = hashlib.file_digest(file, "sha256").hexdigest()
(build / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
print(receipt)
