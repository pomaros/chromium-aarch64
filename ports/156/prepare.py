#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Verify the indexed Terminills snapshot and configure a separate ARM64 port."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
QUEUE = "a6d174dad3b31063dccf291086af64584d314821"
WEB = "e1a3322c4381522751a0f65040e7090ffd67555c"
MANIFEST = "536e52549bad63e66c608fe31a0b124f06ee9b2a53352c87b8d1582eb14dcff5"


def git(root, *args):
    return subprocess.check_output(["git", "-C", root, *args], text=True).strip()


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def warn(ok, message):
    """Report a defect that the build tolerates. Takes the arguments of require()."""
    if not ok:
        print("WARNING: " + message + "\nThe build continues.", file=sys.stderr, flush=True)


def static_tables(compiler, verdict):
    """Compile the probe as the browser is compiled and pass the result to verdict.

    In C++23, Clang 20.1.0 gives a static table that takes the address of an
    'extern const T&' the address of the reference variable instead of the
    address of the object. The table is then a constant that holds 'ptr @ref'.
    A correct compiler fills it at startup from the value of the reference.
    The answer is the same with and without --check: it depends on the
    compiler alone.
    """
    probe = HERE / "probes/clang-p2280.cpp"
    try:
        run = subprocess.run([compiler, "--target=aarch64-unknown-aros", "-std=c++23", "-O1",
                              "-S", "-emit-llvm", "-o", "-", probe],
                             capture_output=True, text=True)
    except OSError as error:
        raise SystemExit(f"{compiler} cannot be run: {error.strerror}")
    require(run.returncode == 0 and "@table" in run.stdout,
            f"{compiler} cannot compile {probe}\n{run.stderr}")
    verdict("ptr @ref }" not in run.stdout,
            f"{compiler} has the static table defect of Clang 20.1.0.\n"
            "In C++23 a static table that takes the address of an 'extern const T&' holds\n"
            "the address of the reference variable, not of the object. A browser built\n"
            "with this compiler relies on the blink-*.patch workarounds, and the tables\n"
            "of eleven known source files stay wrong: see 'The Clang 20.1.0 static table\n"
            "defect' in ports/156/README.md. Apply clang-20.1.0-p2280-static-init.diff to\n"
            "Clang and rebuild it, or name a fixed toolchain with --llvm.")


def verify(src, snapshot, web):
    manifest = (snapshot / "manifest.json").read_bytes()
    require(hashlib.sha256(manifest).hexdigest() == MANIFEST,
            "Unexpected snapshot. Use chromium-aros-patches at " + QUEUE)
    require(git(web, "rev-parse", "HEAD") == WEB, "Unexpected aros-web revision")
    pins = (snapshot / "PINS").read_text().splitlines()
    entries = json.loads(manifest)["repositories"]
    require(len(entries) == len(pins) == 22, "Expected 22 repositories")
    for item in entries:
        name = item["path"]
        repo = src if name == "src" else src / name
        payload = (snapshot / item["patch"]).read_bytes()
        pin = "\t".join((name, item["upstream_url"], item["base"]))
        require(pin in pins and len(payload) == item["bytes"] and
                hashlib.sha256(payload).hexdigest() == item["sha256"],
                "Unexpected patch or pin for " + name)
        require(git(repo, "rev-parse", "HEAD") == item["base"], "Wrong HEAD in " + name)
        require(git(repo, "write-tree") == item["applied_tree"], "Wrong index in " + name)
    print("Verified 22 patch files, bases and staged trees", flush=True)


def overlay(repo, patch, check_only):
    cmd = ["git", "-C", repo, "apply"]
    if subprocess.run(cmd + ["--reverse", "--check", HERE / patch],
                      stderr=subprocess.DEVNULL).returncode == 0:
        return
    require(not check_only, "Missing or modified overlay " + str(patch))
    subprocess.run(cmd + ["--check", HERE / patch], check=True)
    subprocess.run(cmd + [HERE / patch], check=True)


def worker_overlays(repo, source, name, check_only, parts=("affinity", "context")):
    # Later patches touch the failure path, so a reverse check of the
    # affinity patch alone no longer describes the final source. Replay
    # them on the verified staged file and accept only known states.
    patches = [HERE / f"{name}-worker-{part}.patch" for part in parts]
    current = (repo / source).read_bytes()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / source
        path.parent.mkdir(parents=True)
        staged = subprocess.check_output(["git", "-C", repo, "show", ":" + source])
        path.write_bytes(staged)
        states = [staged]
        for patch in patches:
            subprocess.run(["git", "apply", patch], cwd=temp, check=True)
            states.append(path.read_bytes())
    require(current in states, "Unexpected worker changes in " + source)
    require(not check_only or current == states[-1], "Missing worker overlay in " + source)
    for patch in patches[states.index(current):]:
        overlay(repo, patch.name, False)


def install(path, data, check_only):
    if path.exists():
        require(path.read_bytes() == data, "Refusing to overwrite " + str(path))
        return
    require(not check_only, "Missing " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(data)


def credentials_headers(upstream, sdk, tools, check_only):
    """Generate the pinned keyring ABI in the private browser SDK."""
    patch = upstream / "aros/credentials-library-master.patch"
    require(hashlib.sha256(patch.read_bytes()).hexdigest() ==
            "be0b355c17eaad06e7eb0d75974d8cf32706a714b027789c84c18f625c43e128",
            "Unexpected credentials.library patch")
    module = Path("workbench/libs/credentials")
    conf = module / "credentials.conf"
    header = module / "include/credentials.h"
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "include"
        subprocess.run(["git", "apply", "--include=" + str(conf),
                        "--include=" + str(header), patch], cwd=temp, check=True)
        for directory in ("clib", "defines", "inline", "proto"):
            (dest / directory).mkdir(parents=True)
        subprocess.run([tools.resolve() / "genmodule", "-c", conf, "-d", dest,
                        "writeincludes", "credentials", "library"], cwd=temp, check=True)
        require((dest / "proto/credentials.h").is_file(), "Missing credentials interface")
        install(sdk / "include/libraries/credentials.h", (Path(temp) / header).read_bytes(),
                check_only)
        for path in dest.glob("*/*.h"):
            install(sdk / "include" / path.relative_to(dest), path.read_bytes(), check_only)


def videodecoder_headers(sdk, tools, check_only):
    """Generate the interface of videodecoder.library in the private browser SDK."""
    source = HERE / "videodecoder"
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp) / "include"
        for directory in ("clib", "defines", "inline", "proto"):
            (dest / directory).mkdir(parents=True)
        shutil.copy(source / "videodecoder.conf", temp)
        subprocess.run([tools.resolve() / "genmodule", "-c", "videodecoder.conf", "-d", dest,
                        "writeincludes", "videodecoder", "library"], cwd=temp, check=True)
        install(sdk / "include/libraries/videodecoder.h",
                (source / "videodecoder.h").read_bytes(), check_only)
        for path in dest.glob("*/*.h"):
            install(sdk / "include" / path.relative_to(dest), path.read_bytes(), check_only)


def media_args(args):
    """Derive a separate decoder profile without changing the default graph."""
    flag = "media_use_ffmpeg = false"
    require(args.splitlines().count(flag) == 1, "unexpected FFmpeg setting in chrome.args.gn.in")
    return args.replace(flag, """media_use_ffmpeg = true
proprietary_codecs = true
ffmpeg_branding = "Chrome"
media_use_openh264 = false""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("work", "local", "llvm", "sdk", "tools"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="verify an existing setup")
    parser.add_argument("--media", action="store_true",
                        help="also configure out/media-arm64 with FFmpeg, AVC and AAC")
    a = parser.parse_args()
    work = a.work.resolve()
    src = work / "src"
    upstream = work / "queues/upgrade/156"
    verify(src, upstream / "snapshot", work / "aros-web")
    paths = dict(LLVM=a.llvm, SDK=a.sdk, TOOLS=a.tools, L=a.local)
    for key, path in paths.items():
        path = str(path.resolve(strict=True))
        require(all(ch.isalnum() or ch in "/-._+" for ch in path),
                "Unsupported character in path " + path)
        paths[key] = path
    for tool in (a.llvm / "bin/clang++", a.llvm / "bin/llvm-ar",
                 a.tools / "genmodule", a.local / "clang156/bin/clang",
                 a.sdk / "lib/libpthread.a"):
        require(tool.is_file(), "Missing input " + str(tool))
    # A browser from a compiler with the defect still runs on the seven
    # blink-*.patch workarounds. Pass require instead of warn to refuse it.
    static_tables(a.llvm / "bin/clang++", warn)
    parser_header = "third_party/hunspell/src/parsers/textparser.hxx"
    require((src / parser_header).is_file() and
            git(src, "hash-object", parser_header) == git(src, "rev-parse", ":" + parser_header),
            "Restore the pinned Hunspell header " + parser_header)
    credentials_headers(upstream, a.sdk, a.tools, a.check)
    videodecoder_headers(a.sdk, a.tools, a.check)
    for name, header in (("dragonbox", "dragonbox/dragonbox.h"), ("fxdiv", "fxdiv.h")):
        path = f"third_party/{name}/src"
        dep = src / path
        require((dep / "include" / header).is_file() and
                git(dep, "rev-parse", "HEAD") == git(src, "rev-parse", ":" + path),
                "Provision the pinned gitlink at " + path)
    dawn = src / "third_party/dawn"
    go = dawn / "tools/golang/mac-arm64/bin/go"
    require(go.is_file() and "go1.26.6" in subprocess.check_output(
        [go, "version"], text=True).split(), "Provision Dawn's mac-arm64 Go 1.26.6")
    for patch in ("chromium.patch", "v8-consumer.patch", "v8-preserve-most.patch",
                  "base-libcxx.patch", "mojo-clone-vector-bool.patch",
                  "fontconfig-fonts.patch",
                  "skia-user-config.patch", "skia-optional-point.patch",
                  "aros-bindgen.patch", "farmhash-arm64.patch", "origin-comparison.patch",
                  "optional-fallbacks.patch", "xr-transform.patch",
                  "browser-libcxx.patch", "chrome-app-api.patch", "browser-link.patch",
                  "widevine-arm64.patch", "cdm-in-process.patch", "cdm-vp9-profile0.patch", "standalone-profiler.patch",
                  "ozone-shortcuts.patch", "ozone-keymap.patch", "ozone-opaque-windows.patch",
                  "pa-window.patch", "pa-high-ram.patch", "message-pump-wakeup.patch", "angle-passthrough.patch",
                  "blink-tag-factory.patch", "blink-element-types.patch",
                  "blink-attribute-triggers.patch",
                  "blink-no-event.patch", "blink-canvas-atom.patch",
                  "blink-animation-atoms.patch", "blink-svg-names.patch",
                  "scale-aware.patch", "real-memory.patch", "hardware-video.patch",
                  "video-plane.patch", "window-changes.patch", "user-drawers.patch"):
        overlay(src, patch, a.check)
    overlay(src / "third_party/ffmpeg", "ffmpeg-arm64-tables.patch", a.check)
    overlay(src / "third_party/skia", "skia-fontconfig.patch", a.check)
    overlay(src / "v8", "v8-linux-sanitizer-headers.patch", a.check)
    overlay(src / "v8", "v8-trap-constinit.patch", a.check)
    overlay(src / "v8", "v8-aros-jit.patch", a.check)
    worker_overlays(src, "base/threading/aros_native_task.cc", "chromium", a.check,
                    ("affinity", "context", "stack"))
    worker_overlays(src / "v8", "src/base/platform/aros-native-task.cc", "v8", a.check)
    overlay(dawn, "dawn-generator-paths.patch", a.check)
    overlay(dawn, "dawn-go-path.patch", a.check)
    devtools = src / "third_party/devtools-frontend/src"
    if devtools.is_symlink():
        require(git(devtools, "rev-parse", "HEAD") ==
                git(src, "rev-parse", ":third_party/devtools-frontend/src"),
                "Unexpected DevTools revision")
        overlay(devtools, "devtools-symlinks.patch", a.check)
    web_patch = upstream / "aros/aarch64-linuxso/aros-web-arm64-link.patch"
    require(hashlib.sha256(web_patch.read_bytes()).hexdigest() ==
            "69ed57deaf63fb3c5c789795c557a7f3c38dd8ddc637a7ced5a630871967e24d",
            "Unexpected ARM64 aros-web patch")
    overlay(work / "aros-web", web_patch, a.check)
    overlay(work / "aros-web", "cef-host-omnibox.patch", a.check)
    overlay(work / "aros-web", "cef-host-ram-media.patch", a.check)
    overlay(work / "aros-web", "cef-host-profile.patch", a.check)
    overlay(work / "aros-web", "cef-host-names.patch", a.check)
    overlay(src / "cef", "cef-api.patch", a.check)
    overlay(src / "cef", "cef-standalone.patch", a.check)
    overlay(src / "cef", "cef-standalone-prefs.patch", a.check)
    overlay(src / "cef", "cef-close-widgets.patch", a.check)
    rust = work / "rust-arm64"
    if not rust.exists() and not a.check:
        shutil.copytree(upstream / "rust", rust)
    overlay(rust, "rust-probe.patch", a.check)
    install(src / "pomaros156/BUILD.gn", (HERE / "BUILD.gn").read_bytes(), a.check)
    install(src / "build/config/gclient_args.gni",
            (HERE / "gclient_args.gni").read_bytes(), a.check)
    for name in ("v8", "chrome"):
        args = (HERE / (name + ".args.gn.in")).read_text()
        for k, v in paths.items():
            args = args.replace("@" + k + "@", v)
        install(src / ("out/" + name + "-arm64/args.gn"), args.encode(), a.check)
        if name == "chrome" and a.media:
            install(src / "out/media-arm64/args.gn", media_args(args).encode(), a.check)
    print("ARM64 overlay and GN arguments verified")


if __name__ == "__main__":
    main()
