#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Link ARM64 Chrome or resident libraries from an existing private 156 build."""

import argparse
import hashlib
import json
import os
import re
import runpy
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import pack_arm64
import pack_v8
from prepare import WEB, git, require

HERE = Path(__file__).resolve().parent
WORK = Path.cwd()
WEBROOT = WORK / "aros-web"
SRC = WORK / "src"
PROFILE = os.environ.get("AROS_CHROMIUM_PROFILE") or "chrome"
require(PROFILE in ("chrome", "media"), "Expected AROS_CHROMIUM_PROFILE=chrome or media")
OUT = SRC / f"out/{PROFILE}-arm64"
TOOLS, LLVM, SDK = (
    Path(os.environ[key]).resolve(strict=True) for key in ("TOOLS", "LLVM", "SDK")
)
FLAGS = [
    "--target=aarch64-unknown-aros",
    "--sysroot=" + str(SDK),
    "-B" + str(TOOLS),
    "-O2",
    "-mcmodel=large",
    "-fno-pic",
    "-fno-pie",
]
CC = LLVM / "bin/clang"
CXX = LLVM / "bin/clang++"


def run(args, **kw):
    return subprocess.run(args, check=True, **kw)


def module(name, build):
    source = WEBROOT / "libs" / name
    inc = build / "include"
    for d in ["proto", "defines", "inline", "clib", "pragmas"]:
        (inc / d).mkdir(parents=True)
    for action in ["writefiles", "writelibdefs", "writeincludes"]:
        run(
            [
                TOOLS / "genmodule",
                "-c",
                source / (name + ".conf"),
                "-d",
                inc,
                "-l",
                inc,
                action,
                name,
                "library",
            ]
        )

    def compile_c(path, *extra):
        obj = build / (path.stem + ".o")
        run(
            [
                CC,
                *FLAGS,
                "-I",
                inc,
                "-I",
                source,
                "-I",
                source / "include",
                *extra,
                "-c",
                path,
                "-o",
                obj,
            ]
        )
        return obj

    start = compile_c(inc / (name + "_start.c"))
    end = compile_c(inc / (name + "_end.c"))
    rust = build / "rust.rsp"
    if name == "cef-blink":
        out = OUT
        archive = "obj/cef/libcef.a"
        objects = [compile_c(source / "cef_blink_engine_bridge.c")]
        libs = ["-lv8", "-lvulkan", "-lEGL", "-lGL", "-lfontconfig", "-llinuxso"]
        run(
            [
                CC,
                *FLAGS,
                "-I",
                inc,
                "-I",
                source / "include",
                HERE / "probes/CefVersion.c",
                "-o",
                build / "CefVersion",
            ]
        )
    else:
        out = SRC / "out/v8-arm64"
        archive = "obj/v8/libv8_monolith.a"
        run(
            [
                sys.executable,
                WEBROOT / "build/v8-import-table.py",
                SRC / "build/config/aros/v8_library/v8_function_imports.txt",
                inc / "v8-import-table.h",
            ]
        )
        objects = [
            compile_c(
                c,
                '-DLC_LIBDEFS_FILE="v8_libdefs.h"',
                "-DV8_USE_REAL_ENGINE",
                "-DV8_EXACT_IMPORT_TABLE",
            )
            for c in sorted(source.glob("v8*.c"))
        ]
        objects.append(compile_c(source / "engine/platform-context-aros.c"))
        # check-resident extracts the SDK-matched AROS sources into its cwd.
        # Its input paths are relative to the build root.
        for entry in ["aros-web", "src"]:
            (build / entry).symlink_to(WORK / entry, target_is_directory=True)
        resident = Path(
            subprocess.check_output(
                ["sh", HERE / "check-resident"], cwd=build, text=True
            ).splitlines()[0]
        )
        objects += sorted(
            p for p in (resident / "obj").glob("*.o") if p.name != "std_fix.cpp.o"
        )
        require(len(list((resident / "obj").glob("*.o"))) == 10, "incomplete V8 bridge")
        libs = []
    run([sys.executable, WEBROOT / "build/v8-rust-libraries.py", out, rust, archive])
    return [
        CXX,
        *FLAGS,
        "-nostartfiles",
        "-Wl,--no-relax",
        "-Wl,--force-group-allocation",
        "-Wl,-T" + str(SRC / "build/toolchain/aros/aros-relocatable.lds"),
        "-o",
        build / "ordinary.library",
        start,
        *objects,
        "-Wl,--whole-archive",
        out / archive,
        "-Wl,--no-whole-archive",
        "-Wl,@" + str(rust),
        *libs,
        "-lpomaros_browser",
        "-ldebug",
        "-lpthread",
        "-lm",
        "-latomic",
        "-lcybergraphics",
        "-lgraphics",
        "-lintuition",
        "-loop",
        end,
    ]


def browser(build):
    # GN deletes its response file after a successful link. Only the pinned
    # Ninja rule whose response consists of the explicit inputs is supported.
    command = shlex.split(
        subprocess.check_output(
            ["ninja", "-t", "commands", "-s", "chrome"], cwd=OUT, text=True
        )
    )
    command = command[command.index("--") + 1 :]
    require(
        Path(command[0]) == CXX and "--sysroot=" + str(SDK) in command,
        "unexpected Chrome compiler",
    )
    rule = (
        (OUT / "toolchain.ninja")
        .read_text()
        .split("rule link\n", 1)[1]
        .split("\nrule ", 1)[0]
    )
    require("rspfile_content = ${in}\n" in rule, "unexpected Chrome response")
    (line,) = [
        l
        for l in (OUT / "obj/chrome/chrome_initial.ninja").read_text().splitlines()
        if l.startswith("build ./chrome: link ")
    ]
    files = line.split(" |")[0].split()[3:]
    require(
        "obj/cef/libcef.a" in files and all((OUT / f).is_file() for f in files),
        "missing Chrome input",
    )
    rsp = build / "chrome.rsp"
    rsp.write_text(" ".join(files))
    command[command.index("./chrome")] = str(build / "ordinary")
    command[command.index("@./chrome.rsp")] = "@" + str(rsp)
    return command


def reachable_only(text, module):
    """The script for a link that drops what nothing reaches.

    A module is loaded whole and AROS has no demand paging, so every unused
    function is memory in use. The module's own start and end objects and the
    AROS symbol sets stay. Nothing in the engine catches an exception: a throw
    inside libc++ ends the program with or without unwind tables, so they go
    too, and the unwinder sees an empty table.
    """

    def once(old, new):
        nonlocal text
        require(text.count(old) == 1, "unexpected AROS script: " + old)
        text = text.replace(old, new)

    def whole(kind):
        return "".join(
            f"    KEEP(*{module}_{part}.o({kind} {kind}.*))\n" for part in ("start", "end")
        )

    once("*(.tag.*)", "KEEP(*(.tag.*))")
    once("*(.text.romtag)", "KEEP(*(.text.romtag))")
    once("    *(.aros.startup)\n", "    KEEP(*(.aros.startup))\n" + whole(".text"))
    once("    *(.rodata)\n", whole(".rodata") + "    *(.rodata)\n")
    once("    *(.data)\n", whole(".data") + "    *(.data)\n")
    start = text.index("  .eh_frame :")
    end = text.index("  }\n", start) + 4
    require("KEEP (*(.eh_frame))" in text[start:end], "unexpected AROS script")
    text = text[:start] + text[end:]
    once(
        "    __PROGRAM_ENTRIES_END__ = .;\n",
        "    __PROGRAM_ENTRIES_END__ = .;\n    . = ALIGN(8);\n"
        "    PROVIDE(__eh_frame_start = .);\n    QUAD(0)\n"
        "    PROVIDE(__eh_frame_end = .);\n",
    )
    once("  .gcc_except_table : { *(.gcc_except_table .gcc_except_table.*) }\n", "")
    once("/DISCARD/ : { ", "/DISCARD/ : { *(.eh_frame) *(.gcc_except_table .gcc_except_table.*) ")
    # Named here, or the linker places them in front of the code.
    once(
        "  .rodata1 : { *(.rodata1) }\n",
        "  flags_help_cold : { *(flags_help_cold) }\n"
        "  protodesc_cold : { *(protodesc_cold) }\n",
    )
    return text


REACHABLE = ["--gc-sections", "-z", "nostart-stop-gc", "--icf=all"]


def final_link(build, cwd, preview, script, module=None):
    # Reuse Terminills' normalization and PIC veneer pass. Clang expands
    # response files in -### output, exceeding macOS ARG_MAX for Chrome.
    linker = runpy.run_path(str(WEBROOT / "build/aros-aarch64-engine-link.py"))
    (line,) = [l for l in preview.splitlines() if 'collect-aros"' in l]
    original = shlex.split(line)
    require(Path(original[0]) == TOOLS / "collect-aros", "unexpected linker")
    text = linker["normalized_script"](script.read_text())
    require(". = 0;" in text and "*(.aros.startup)" in text, "unexpected AROS script")
    text = text.replace("*(.aros.startup)", "*(.aros.startup)\n    *(.text.romtag)")
    text = text.replace(
        "  /DISCARD/ : { *(.note.GNU-stack) }",
        "  .got : { *(.got) }\n  .tdata : { *(.tdata .tdata.*) }\n  .tbss : { *(.tbss .tbss.*) }\n  /DISCARD/ : { *(.note.GNU-stack .note.gnu.build-id) }",
    )
    if module:
        text = reachable_only(text, module)
    ld = build / "native.ld"
    ld.write_text(text)
    skip = {
        "--force-group-allocation",
        "--build-id",
        "--eh-frame-hdr",
        "--fatal-warnings",
    }
    args = [a for a in original if a not in skip and not a.startswith("-T")]
    elf = build / "native.elf"
    args = linker["final_arguments"](
        args, LLVM / "bin/ld.lld", ld, elf, build / "native.map"
    )
    # The static AROS runtime provides the clock symbols referenced by
    # libc++. Its ELF .deplibs metadata also names the Linux rt library.
    args += ["--no-dependent-libraries", "--no-relax", "--error-limit=16", "-maarch64elf"]
    if module:
        args += REACHABLE
    rsp = build / "native.rsp"
    rsp.write_text("\n".join(shlex.quote(a) for a in args[1:]) + "\n")
    run([args[0], "@" + str(rsp)], cwd=cwd)
    return elf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["Chrome", "cef-blink", "v8"])
    parser.add_argument("build", type=Path, help="new private directory")
    options = parser.parse_args()
    require(git(WEBROOT, "rev-parse", "HEAD") == WEB, "unexpected aros-web revision")
    build = options.build.absolute()
    build.mkdir(parents=True)
    target = options.target
    if target == "Chrome":
        cwd = OUT
        command = browser(build)
        output = build / "Chrome"
    else:
        cwd = build
        command = module(target, build)
        output = build / (target + ".library")
    preview = run([*command, "-###"], cwd=cwd, stderr=subprocess.PIPE, text=True).stderr
    (build / "preview").write_text(preview)
    log = build / "collect.log"
    with tempfile.TemporaryDirectory(dir=build) as temp:
        with log.open("w") as stream:
            run(
                command,
                cwd=cwd,
                env=dict(os.environ, COLLECT_AROS_DEBUG="1", TMPDIR=temp),
                stdout=stream,
                stderr=subprocess.STDOUT,
            )
        if target == "v8":
            pack_v8.package(build / "ordinary.library", output)
        else:
            match = re.search(
                r"keeping intermediates: tempoutput=.*? ldscript=(.*?) ldresponse=",
                log.read_text(),
            )
            require(match, "missing collect-aros linker script")
            elf = final_link(
                build, cwd, preview, Path(match[1]), target if target == "cef-blink" else None
            )
            pack_arm64.package(elf, output)
    with output.open("rb") as binary:
        result = {
            "name": output.name,
            "bytes": output.stat().st_size,
            "sha256": hashlib.file_digest(binary, "sha256").hexdigest(),
        }
    (build / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(result, flush=True)


if __name__ == "__main__":
    main()
