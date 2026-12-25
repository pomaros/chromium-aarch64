# Chromium 156 with Widevine on a Raspberry Pi

For a build made from [Terminills' Chromium 156 branch](https://github.com/terminills/chromium-aros-patches/tree/chromium-156-aros-cef).
The patches named here were made against its revision `a6d174d`, so they apply
to that tree directly. The rest of this repository is not needed for them.

**Nothing on this page has run on a Raspberry Pi.** The patches run on an Apple
M1. What is said about the Pi comes from reading its kernel in AROS master
(`d02e9b6ff6`, 22 December 2026).

## What to take

| Piece | Why | On a Pi |
| --- | --- | --- |
| `linuxso-*.patch` | The loader reads Google's current ARM64 module | Apply all of them, build without page protection (below) |
| [linuxso-window.patch](linuxso-window.patch) | The module reserves 32 GiB of address space. The loader put that at 2 TiB, but the Pi kernel ends at 512 GiB | Made for the Pi, compiled only |
| [widevine-arm64.patch](widevine-arm64.patch) | Chromium looks for the ARM64 module | As is |
| [cdm-in-process.patch](cdm-in-process.patch) | Two sites can use Widevine at the same time. Without it the second one waits for ever, with no error | As is |
| [cdm-vp9-profile0.patch](cdm-vp9-profile0.patch) | VP9 with the older Raspberry Pi OS module | Only for that module |
| [InstallWidevine](../../tools/install-widevine/InstallWidevine.c) | Fetches the module from Google | As is, needs `C:curl` |

## 1. The kernel

The module makes Linux system calls directly. The loader answers them through a
small hook in `arch/aarch64-native/kernel/syscall.c`, the Pi's own kernel. That
hook is Terminills' work and is in the same branch:
`upgrade/156/aros/aarch64-linuxso/0002-aarch64-native-loader.patch`. Without it
the loader stops with `kernel lacks required AArch64 SVC extension hook`.

If your compiler emits native thread-local storage, the program loader must
know the TLSDESC relocations (types 562, 563, 564 and 569). AROS master does not.
[pomaros/aros-core](https://github.com/pomaros/aros-core) has an implementation:
`rom/dos/elf_tls.c` for the loader and
`arch/aarch64-native/kernel/task_context.h` for the Pi kernel. The Pi part has
passed host tests only. A build with `-femulated-tls` does not need it.

## 2. The loader

[build-linuxso.py](build-linuxso.py) takes the loader from Terminills' branch,
checks it, applies our patches in order and builds everything. Put the branch in
a directory named `queues`, then:

```sh
export SDK=/path/to/AROS/Developer TOOLS=/path/to/host/tools LLVM=/path/to/aros/llvm
python3 /path/to/chromium-aarch64/ports/156/build-linuxso.py "$PWD/linuxso-pi" --no-page-protect
```

`--no-page-protect` is needed because the Pi kernel has no page protection call.
AROS memory is executable there, so nothing else changes. The result is
`liblinuxso.a`, to be linked into the engine, and `LinuxSO`, a test command.

The script expects Clang with LLVM's libunwind. For another compiler, take the
patched sources from `linuxso-pi/compiler/linuxso` and build them in your tree
without `LSO_LLVM_UNWIND`.

The Pi kernel never hands out the same window twice, and there is room for
eight of 32 GiB. Each start of the browser with Widevine, and each test
of step 5, takes one. After eight, reboot.

## 3. The browser

From the Chromium `src` directory, on top of Terminills' snapshot:

```sh
git apply /path/to/chromium-aarch64/ports/156/widevine-arm64.patch
git apply /path/to/chromium-aarch64/ports/156/cdm-in-process.patch
```

Commercial services send H.264 and AAC. Our build arguments for these are in the
[media profile](README.md#optional-avc-and-aac-build). Check the patent
situation where you live before you share such a build.

## 4. The module

`InstallWidevine` is a single C file for the AROS SDK.
[build](../../tools/install-widevine/build) shows the compiler command.
The argument is the directory that holds `resources.pak`:

```text
Stack 1000000
InstallWidevine SYS:System/CEF
```

## 5. Check, one step at a time

First load the module without the browser. This takes seconds and shows most
problems. Close the browser before.

```text
Stack 1000000
SetEnv LINUXSO_DEBUG 1
LinuxSO SYS:System/CEF/WidevineCdm/_platform_specific/linux_arm64/libwidevinecdm.so "GetCdmVersion void:InitializeCdmModule_4 void:DeinitializeCdmModule"
```

The version must appear, and both calls must return. The debug output has the
reason when they do not:

| Message | Meaning |
| --- | --- |
| `kernel lacks required AArch64 SVC extension hook` | The kernel hook of step 1 is missing |
| `reserve(800000000) -> window ...`, then `KrnMapGlobal(...) failed` | The window is outside what the kernel can map |
| `window space exhausted` | Eight windows are used: reboot |
| Unresolved symbols or relocations | A loader patch is missing |

Then start the browser host with `--platform linux`. Without it sites see an
unknown system and refuse. The [encrypted test stream](WIDEVINE.md#play-the-encrypted-test-stream)
needs no account. Try a commercial service last.

## Drawing and video decoding

Expect both on the CPU at first. The browser host looks for a Vulkan device and
draws in software when there is none. `--software-rendering` forces that.

Video is the interesting part, because AROS already decodes on the Pi's own
hardware, thanks to Bo Ståle Kopperud's work:

- Pi 1 to 4: H.264 and others through the VideoCore firmware. AROS has
  `libmmal`, and the FFmpeg in AROS contrib has the `h264_mmal` decoder.
- Pi 4 and 5: HEVC, in the Pi graphics driver (`vcgfx`).

Chromium decodes H.264 with FFmpeg as well, but with its own copy, and it asks
for the default software decoder: `avcodec_find_decoder` in
`media/filters/ffmpeg_video_decoder.cc`. **The lead to follow on a Pi 4** is to
build Chromium's FFmpeg with `h264_mmal` and choose it by name there, with the
software decoder as the fallback. The decoder can return ordinary YUV 4:2:0
frames, which is what Chromium expects. Two things need care: it returns frames
late, and it has a limited number of buffers. Nobody has tried this.

The other way in is [`videodecoder.library`](HARDWARE-VIDEO.md): Chromium opens
it when it is there and hands it compressed packets. It knows
VP9, H.264 and HEVC. A library for a Pi 4 can offer H.264 alone, one for a Pi 5
HEVC alone.

The Pi 5 has no H.264 decoder, only HEVC, which few sites send to a browser.
VP9 and AV1 stay on the CPU on every Pi. YouTube sends H.264 up to 1080p when
the browser does not offer VP9 or AV1.

This does not help protected video: the Widevine module decrypts and decodes by
itself and returns finished frames.

## Tell us

Results from a Pi, good or bad, are welcome as an issue in this repository.
