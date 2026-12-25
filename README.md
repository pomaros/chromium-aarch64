# Chromium for AROS on ARM64

Patches, build scripts and tests that run Chromium 156 natively on AROS on
AArch64 machines.

**The port itself is the work of Terminills.** This repository starts from
[chromium-aros-patches](https://github.com/terminills/chromium-aros-patches)
and [aros-web](https://github.com/terminills/aros-web), which bring Chromium,
V8 and CEF to AROS, and adds what ARM64 needed on top. Many thanks to Terminills
for this work and for publishing it. Without it there would be nothing here.

Bo Ståle Kopperud wrote [a build of the same port](ports/156/RASPBERRY-PI.md#a-build-from-the-aros-tree)
for the AROS build tree. The fix for the
[Clang 20.1.0 defect](ports/156/README.md#the-clang-2010-static-table-defect)
that gets Blink's static tables wrong and the patches for fonts, for opaque
windows, for Mojo arrays of booleans and for H.264 on the Raspberry Pi's video hardware
come from it. Many thanks to him as well.

## How far it goes

On a MacBook Air M1 running PomAROS, as of 24 December 2026:

| | |
| --- | --- |
| Browsing | Works. Chromium 156.0.8078.96, native, with a profile kept on disk |
| Page drawing and WebGL | Work on the GPU, through ANGLE and Vulkan |
| JavaScript and WebAssembly | Compiled to machine code where the kernel offers executable pages, interpreted elsewhere (then without WebAssembly) |
| Video and sound | Work: VP8, VP9, H.264 and AAC, YouTube included (H.264 and AAC need the [media build](ports/156/README.md#optional-avc-and-aac-build)). VP9, H.264 and HEVC are decoded by the video hardware where there is a [`videodecoder.library`](ports/156/HARDWARE-VIDEO.md), everything else by the CPU |
| Protected video | Works with Google's Widevine module. Disney+ plays a film. The module decodes on the CPU too |
| Hardware video decoding | VP9, H.264 and HEVC on the M1, 8 and 10 bits (H.264 8 bits only), up to 4K at 60 frames per second |
| AV1 | Not available. HEVC needs the video hardware, there is no decoder on the CPU for it |
| Safety | One process and no sandbox: a test build, not a browser for daily use |

An ARM64 virtual machine in QEMU runs it too, with everything drawn by the CPU.
Nobody has reported a Raspberry Pi run yet:
[what to take, what to change, and two untested patches for its video hardware](ports/156/RASPBERRY-PI.md).
No binary is published here.

## What is in it

| | |
| --- | --- |
| [ports/156](ports/156/README.md) | The Chromium 156 port: patches, build steps, checks |
| [ports/156/RASPBERRY-PI.md](ports/156/RASPBERRY-PI.md) | For a Raspberry Pi build made from Terminills' sources |
| [ports/156/HARDWARE-VIDEO.md](ports/156/HARDWARE-VIDEO.md) | Video hardware: the library Chromium looks for, and how to write one for another machine |
| [ports/156/WIDEVINE.md](ports/156/WIDEVINE.md) | Protected video, and `InstallWidevine`, which fetches the module from Google |
| [ports/156/LINUXSO.md](ports/156/LINUXSO.md) | The loader for Linux shared objects that Widevine needs |
| [ports/156/NATIVE-LINK.md](ports/156/NATIVE-LINK.md) | Final link and packaging of the AROS modules |
| [tools](tools/README.md) | Stand-alone tools, and the older Chromium 124 queue |

The operating system is in [pomaros/aros-core](https://github.com/pomaros/aros-core).
Apple drivers and firmware are not part of either repository.

## Build

You need a Chromium 156 checkout, Terminills' two repositories at the revisions
named in [the port's instructions](ports/156/README.md#inputs), an AROS SDK and
an LLVM toolchain for AArch64 AROS. The scripts check every revision and digest
before they apply a patch, and stop on the first difference.

Host-side tests need no Chromium checkout:

```sh
python3 tools/verify-patches.py
python3 -m unittest discover -s tests
```

## Licences

Original tools and documents are under the [MIT licence](LICENSE), Copyright (c)
2026 John Knipper. Every patch keeps the licence of the project it changes:
Terminills publishes the AROS port under the AROS Public License 1.1, and
Chromium, V8, ANGLE, Skia and Dawn have their own. See [NOTICE.md](NOTICE.md).
The Widevine module belongs to Google and is never distributed here.
