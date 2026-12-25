#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Build fontconfig 2.16.0 for AROS and put libfontconfig.a and its headers in the private browser SDK.

It uses the FreeType and libxml2 of the Chromium checkout, which the engine
already contains. Run it after prepare.py and before Chromium's GN."""

import argparse
import concurrent.futures
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHA256 = "6a33dc555cc9ba8b10caf7695878ef134eeb36d0af366041f639b1da9b6ed220"
SOURCES = ("atomic cache cfg charset compat dbg default dir format freetype fs hash init lang list "
           "match matrix name objs pat ptrlist range serialize stat str weight xml").split()

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("tarball", type=Path, help="fontconfig-2.16.0.tar.xz from freedesktop.org")
parser.add_argument("--dest", type=Path, help="install here instead of in $SDK")
args = parser.parse_args()
sdk, llvm, tools = (Path(os.environ[key]).resolve(strict=True) for key in ("SDK", "LLVM", "TOOLS"))
src = Path.cwd() / "src"
dest = (args.dest or sdk).resolve()
if hashlib.sha256(args.tarball.read_bytes()).hexdigest() != SHA256:
    raise SystemExit("Unexpected fontconfig archive")

freetype = [f"-I{src}/third_party/freetype/{d}" for d in ("include", "include/freetype-custom", "src/include")]
libxml = [f"-I{src}/third_party/libxml/{d}" for d in ("src/include", "linux/include")]
compiler = [str(llvm / "bin/clang"), "--target=aarch64-unknown-aros", f"--sysroot={sdk}", f"-B{tools}",
            "-mcmodel=large", "-fno-pic", "-fno-pie", "-O2"]
with tempfile.TemporaryDirectory() as temp:
    temp = Path(temp)
    subprocess.run(["tar", "xf", args.tarball.resolve(), "-C", temp], check=True)
    fc = temp / "fontconfig-2.16.0"
    with (HERE / "fontconfig-2.16.0-aros.diff").open("rb") as patch:
        subprocess.run(["patch", "-s", "-p1"], cwd=fc, stdin=patch, check=True)
    build = temp / "build"
    build.mkdir()
    # Chromium's FreeType has no BDF and no font format query.
    env = dict(os.environ, ac_cv_func_FT_Get_PS_Font_Info="yes", ac_cv_func_FT_Has_PS_Glyph_Names="yes",
               ac_cv_func_FT_Done_MM_Var="yes", ac_cv_func_FT_Get_BDF_Property="no",
               ac_cv_func_FT_Get_X11_Font_Format="no")
    subprocess.run([fc / "configure", "--host=aarch64-unknown-linux", "--disable-shared", "--disable-docs",
                    "--disable-nls", "--enable-libxml2", "--with-default-fonts=Fonts:TrueType",
                    "--with-arch=aarch64-aros", "CC=" + " ".join(compiler), "CC_FOR_BUILD=cc",
                    f"AR={llvm}/bin/llvm-ar", f"RANLIB={llvm}/bin/llvm-ranlib",
                    "FREETYPE_CFLAGS=" + " ".join(freetype), "FREETYPE_LIBS= ",
                    "LIBXML2_CFLAGS=" + " ".join(libxml), "LIBXML2_LIBS= "],
                   cwd=build, env=env, stdout=subprocess.DEVNULL, check=True)
    config = build / "config.h"  # AROS maps no files: read the cache instead
    config.write_text(config.read_text().replace("#define HAVE_MMAP 1", "/* #undef HAVE_MMAP */"))
    for directory, targets in (("fc-case", []), ("fc-lang", []), ("src", [
            "fcalias.h", "fcaliastail.h", "fcftalias.h", "fcftaliastail.h", "fcobjshash.h"])):
        subprocess.run(["make", "-s", "-C", build / directory, *targets], stdout=subprocess.DEVNULL, check=True)
    flags = ["-w", "-DHAVE_CONFIG_H", "-D_GNU_SOURCE", '-DFC_CACHEDIR="HOME:.cache/fontconfig"',
             '-DCONFIGDIR="Fonts:fontconfig/conf.d"', '-DFONTCONFIG_PATH="Fonts:fontconfig"',
             '-DFC_TEMPLATEDIR="Fonts:fontconfig/conf.avail"',
             '-DFT_CONFIG_OPTIONS_H="freetype-custom/freetype/config/ftoption.h"',
             *(f"-I{build / d}" for d in ("", "src", "fc-case", "fc-lang")),
             *(f"-I{fc / d}" for d in ("", "src", "fc-case", "fc-lang")), *freetype, *libxml]

    def compile_c(name):
        out = build / (name + ".o")
        subprocess.run([*compiler, *flags, "-c", fc / "src" / (name + ".c"), "-o", out], check=True)
        return out

    with concurrent.futures.ThreadPoolExecutor() as pool:
        objects = list(pool.map(compile_c, ["fc" + name for name in SOURCES] + ["ftglue"]))
    (dest / "lib").mkdir(parents=True, exist_ok=True)
    (dest / "include/fontconfig").mkdir(parents=True, exist_ok=True)
    subprocess.run([llvm / "bin/llvm-ar", "rcs", build / "libfontconfig.a", *objects], check=True)
    shutil.copy(build / "libfontconfig.a", dest / "lib")
    for header in ("fontconfig.h", "fcfreetype.h", "fcprivate.h"):
        shutil.copy(fc / "fontconfig" / header, dest / "include/fontconfig")
print("Installed", dest / "lib/libfontconfig.a")
