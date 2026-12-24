# Chromium for AROS on ARM64

Patches, build scripts and tests that run Chromium 156 natively on AROS on
AArch64 machines.

**The port itself is the work of Terminills.** This repository starts from
[chromium-aros-patches](https://github.com/terminills/chromium-aros-patches)
and [aros-web](https://github.com/terminills/aros-web), which bring Chromium,
V8 and CEF to AROS, and adds what ARM64 needed on top. Many thanks to Terminills
for this work and for publishing it. Without it there would be nothing here.

## Where it is

| | State on 24 December 2026 |
| --- | --- |
| Browser | Chromium 156.0.8078.96 runs natively on a MacBook Air M1 under PomAROS |
| Graphics | Page drawing and WebGL on the GPU, through ANGLE and Vulkan |
| Video and sound | YouTube plays with sound. All decoding is done by the CPU |
| Protected video | Google's Widevine module loads. Disney+ plays a film |
| QEMU | Runs in an ARM64 virtual machine, drawn by the CPU |
| Raspberry Pi | Not tried here. [What to take and what to change](ports/156/RASPBERRY-PI.md) |

It is a test build, not a release: the browser runs in a single process and
without a sandbox. No binary is published here.

## What is in it

| | |
| --- | --- |
| [ports/156](ports/156/README.md) | The Chromium 156 port: patches, build steps, checks |
| [ports/156/RASPBERRY-PI.md](ports/156/RASPBERRY-PI.md) | For a Raspberry Pi build made from Terminills' sources |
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
