# Final link for AArch64 AROS

Use the [pinned 156 workspace](README.md) with its private matching SDK,
LLVM, tools and source revisions. Run from the workspace root with PORT,
L, LLVM, SDK, TOOLS and CORE set as in the build instructions. Use Python
3.11 or newer. Finish the Ninja archives and browser first. After updating
the overlays, reapply prepare.py and refresh the affected Ninja targets.

```sh
python3 "$PORT/prepare.py" --work "$PWD" --local "$L" --llvm "$LLVM" \
    --sdk "$SDK" --tools "$TOOLS" --check
ninja -C src/out/v8-arm64 -j 3 v8_monolith
ninja -C "src/out/${AROS_CHROMIUM_PROFILE:-chrome}-arm64" -j 3 obj/cef/libcef.a chrome
build=$(mktemp -d "$PWD/native156.XXXXXXXX")
"$PORT/build-engine-support" "$build/support"
python3 "$PORT/link-native.py" v8 "$build/v8"
python3 "$PORT/link-native.py" cef-blink "$build/engine"
python3 "$PORT/link-native.py" Chrome "$build/browser"
```

Each link takes a new output directory. Keep the receipt and matching
native.elf and native.map for crash diagnosis. Allow several GiB for
intermediate files per target. The support script obtains the Vulkan
loader sources from the exact core revision recorded by the SDK.

## Why this step matters

The normal relocatable link leaves out-of-range branches and weak TLS
initializer GOT references for LoadSeg. Reuse the pinned aros-web linker
script normalization and LLD PIC veneer pass. Put the final link arguments
in a response file on macOS. Check branch destinations before discarding
resolved in-image branch relocations. Preserve writable data, zero-fill
storage and per-thread data separately. Restore the AROS TLS descriptor
sequence after LLD resolves it for a standalone executable.

The engine link drops the functions nothing reaches, folds identical ones
and leaves out the unwind tables: 415 MB in memory became 301 MB. AROS loads
a module whole, so this is memory in use, not file size. The objects are
compiled without a section for each function, because the AROS branch of
`build/config/compiler/BUILD.gn` excludes `-ffunction-sections`; a build with
it should drop more.

The only accepted GOT references here are absent weak C++ TLS initializers.
The browser and engine use LLD's resolved zero slots. The smaller resident
V8 link uses an aligned zero slot in BSS. Any other GOT use needs review.
If a link ever stops with `unsupported GOT`, the model to follow is
`build/aros-aarch64-engine-image.py` in
[Bo Ståle Kopperud's port](RASPBERRY-PI.md#a-build-from-the-aros-tree), which
accepts a filled `.got` and gives every filled slot a load-time
`R_AARCH64_ABS64` relocation, while the zero slots of absent weak symbols stay
zero.
These scripts depend on the exact toolchain, layout and upstream pins.

## AArch64 loader compatibility

This build requires AROS native thread-local storage in LoadSeg and Exec.
An AArch64 processor alone does not establish compatibility. In the 156
preview, the first `R_AARCH64_TLSDESC_ADR_PAGE21` relocation in
`.rela.text` is number 2373 in `cef-blink.library` and number 13363 in
`v8.library`. These indices change with the link. An unknown type 562
at either point stops loading before graphical initialization. The loader
must handle the full 562, 563, 564, 569 sequence, initialize TLS sections
and resolve independent storage for each task. Replacing the launcher or
selecting software rendering leaves these requirements unchanged.

Keep this build on a matching OS. A port to a system without native TLS
would need compatible Chromium and V8 objects, task-local runtime support
and a corresponding packaging path. The current packer deliberately
requires native TLS evidence. Never discard unknown relocations.

## Apple GPU and video test

`build-engine-support` also builds `GPUCaps`, `ServeGPU` and `TryGPU`.
Use a separate test copy of the complete Chromium drawer, with the matching
Vulkan loader. Copy the three test files to RAM: on AROS. Start TCP/IP with
loopback enabled, leave port 19858 free, and run one command per cold host.
The normal preview launcher stays in software mode.

```text
Execute RAM:TryGPU DATA:Chromium156 SOFTWARE
Execute RAM:TryGPU DATA:Chromium156
```

The launcher refuses to reuse an active CEF host. Close the test session
and wait for its host to exit before switching modes. Keep the two RAM:
profiles separate. The GPU run requires Vulkan 1.1, the native AROS
surface API, a hardware Apple device, a graphics queue and swapchain
support. A Mesa device must also identify its driver as Honeykrisp via
`VkPhysicalDeviceDriverProperties`. A missing prerequisite stops this run. Inspect stdout for the
device and Vulkan Video extensions. Capture the serial log and screenshot
through `GPU1 DONE`. A timeout, crash or missing result needs investigation.

* Check `chrome://gpu` for the compositing status and the native ANGLE
  Vulkan renderer. A device listing alone cannot establish page acceleration.
* `GPU1` identifies the WebGL renderer and checks a textured draw with a
  known green pixel. SwiftShader and other software renderers are controls.
  With both contexts available, the first square changes from green to
  the red decoded texture. The WebGL 1 control stays green. The remaining
  red squares each display one decoded frame in a separate 2D context.
* `VIDEO1` submits one red 64x64 VP9 or H.264 key frame to WebCodecs under
  each hardware preference. Expect one frame and correct pixels for each
  supported codec. The texture check uses the first working WebGL context,
  resets the texture to green and uploads the decoded frame directly.
  A passing upload can still use CPU decoding or a memory copy.
* Verify decoder identity with media logs and hardware completion evidence
  before claiming hardware decode. In this Chromium revision the WebCodecs
  hardware-only route needs an external decoder factory. An AROS build
  with `ENABLE_MOJO_VIDEO_DECODER=0` lacks the Mojo route. Vulkan Video
  flags cannot establish availability of a separate Apple video decoder.

Use the matching ServeGPU and TryGPU binaries. The server publishes the
AROS.Chromium.ServeGPU.19858 message port only after listen succeeds.
The launcher waits up to ten seconds without consuming the one HTTP
connection. Check the ServeGPU listening and response lines on DEBUG.
A refused connection before GPU1 START is a page-load failure. Keep the
attempt in the denominator.

Run `python3 "$PORT/check-gpu-video.py" run-*.serial` on one capture
per cold M1 run. It counts runs with both native WebGL shader checks
and all four software or default frame uploads. An incomplete render
trial returns a nonzero exit code. The hardware-preference pixel count
is separate and does not establish hardware decoder identity.

Run `python3 -B -m unittest discover -s tests -p test_gpu_video.py` with
SDK set and FFmpeg on PATH to check the native selection policy and both
encoded frames. The test vectors are generated from a solid red color
source at 1 fps, one frame in yuv420p. VP9 uses lossless libvpx-vp9 with
the IVF file and frame headers removed. AVC uses libx264 baseline level
3.0, no B frames and no SEI, in Annex B format.

### I420 video conversion on the GPU

Use a separate boot for this test. Copy the `ServePlanes` binary to
`RAM:ServeGPU`, alongside `RAM:GPUCaps` and `RAM:TryGPU`. Use the same
launcher and loopback port as above. Keep the installation on disk unchanged.

```text
Execute RAM:TryGPU DATA:Chromium156
```

Capture the serial log through `PLANES1 DONE` or `PLANES1 failed=`.
Use `python3 -B "$PORT/check-video-planes.py" --surfaces run.serial`.
Each codec must report 98,304 full image samples, followed by 90,720
samples each for cropped I420 and synthetic NV12. The checker also
accepts complete earlier full image tests with `--full-frame`. Omit
both options to accept Preview 2 logs with 32 samples per codec.
The JSON flags `full_frame` and `surfaces` identify coverage.
A software renderer, a missing frame check, an alert or an incomplete run
fails the native check. Restore the original ServeGPU for the GPU1 test.

WebCodecs requests software decoding for two 128 by 96 clips. Each begins
with one key frame followed by seven inter frames. The page copies I420
planes to host memory, uploads them to three reusable R8 textures and runs
a BT.601 limited-range conversion in a WebGL 2 fragment shader. The check
compares every pixel against the rotating quadrant pattern, including the
outer edges and both sides of each color boundary. It allows up to 12
levels of RGB error per channel and requires opaque alpha.

A second view starts at (2, 4) and covers 126 by 90 pixels. WebCodecs
copies its I420 planes into separate offsets with 160, 80 and 96 bytes
per row. The test reuses the luma texture and interleaves the two chroma
planes on the CPU to model NV12. Its RG8 texture uses 80 texels for a
160-byte row. Both views use the original pattern in coded coordinates
as their reference. No native NV12 decoder surface is imported.

This verifies the conversion and texture path only. Readback synchronizes each frame.
It gives no playback performance measure or hardware decode evidence.

Run `python3 -B tests/test_video_planes.py -v` from the repository root.
FFmpeg and ffprobe verify both clips independently. Set `CHROME` to a
local Chrome executable to exercise SwiftShader with a stale frame,
a one-pixel chroma shift, a corrupted corner pixel, an incorrect crop
origin, a mismatched chroma stride and reversed UV channels. Regenerate
the embedded data with
`python3 -B "$PORT/probes/make-plane-vectors.py"` using an FFmpeg build
with libvpx-vp9 and libx264. Encoder versions can change the bytes.

### Copying a linear NV12 surface into a VideoFrame

The isolated `probes/nv12_frame.cc` adapter takes two CPU-readable planes.
The producer supplies the actual UV offset, which may follow extra luma
rows. Use even coded dimensions and an even crop origin. Keep the surface
alive and synchronized through the call. The adapter checks both source
and destination extents, copies active bytes into a zero-initialized frame,
and carries the crop, natural size, color space and timestamp. The caller
can return the original surface immediately afterwards.

Run the copy tests from this repository in a fresh output directory.

```sh
out=$(mktemp -d)
c++ -std=c++20 -Wall -Wextra -Werror -fsanitize=address,undefined \
  -fno-sanitize-recover=all tests/test_nv12_copy.cc -o "$out/check"
"$out/check"
```

An optional directory argument checks `quadrants`, `126x90` and `1024x272`
in both `.padded` and `.nv12` form. The former uses 64-byte pitch alignment
and 16-row luma alignment. The latter is the tight reference. The same
test runs on AROS with a volume such as `VMWORK0:` as its argument.

To exercise Chromium 156's own VideoFrame allocation and lifetime, run
this from the prepared workspace root with the environment above, the
chrome profile and a fresh destination.

```sh
python3 -B "$PORT/build-nv12-frame.py" "$PWD/nv12-check"
```

This queries Ninja for the media flags and compiles only the adapter and
probe. It reuses the CEF thin archive, including the original VideoFrame
object. Keep `receipt.json` with the executable. Place `NV12Roundtrip` and
the matching `vulkan.library` from the support build on a guest volume.
The executable needs that library at startup. The copy test uses no GPU.
On older guest images, include the matching `dos64.library` to avoid a
misleading shell diagnostic about optional file support on a failed test.

```text
Stack 4194304
Assign LIBS: VMWORK0: ADD
VMWORK0:NV12Roundtrip
VMWORK0:NV12Roundtrip VMWORK0:reference.nv12
```

The first invocation generates a pattern. The optional second invocation
reads eight tightly packed 128×96 NV12 frames, exactly 147456 bytes. Supply
your own file. Both tests reuse two input buffers with 160 and 192 byte
strides, clear them and verify all eight live frames in reverse order.
Look for `frames=8 nv12=147456 crop=pass color=pass timestamp=pass ownership=pass`.
An unreadable, short or oversized file must return 10. This standalone
test covers the handoff of decoded pixels. Browser playback still requires
a decoder factory and a lifecycle test inside Chrome.

Both inputs also exercise the overload taking a VideoFramePool.
It clears the exposed padding of recycled frames after copying coded
pixels. Expect `VFRAME reuse=pass padding=pass shutdown=pass` after
reusing a deliberately dirtied frame while another remains live.

### Isolated PartitionAlloc measurement

For kernels where unhinted public mappings always land above the address
pool bitmap, a large allocation may map and release pages before using the
tracked Exec allocation. To measure that cost, compile one alternative
object in the same prepared workspace as the NV12 check.

```sh
python3 -B "$PORT/build-pa-probe.py" "$PWD/pa-probe"
```

The script applies pa-exec-probe.patch to a private header copy. Only
unhinted non-executable PartitionAlloc requests from 1 MiB up to but
excluding 64 MiB use the direct Exec path in this test. Larger unhinted
requests already take that path. The probe leaves V8, other tags and exact
address requests alone. The prepared sources and Ninja output stay intact.
The standard build does not enable this experiment.

For an isolated link replace the single allocator_core/page_allocator.o
entry in a copy of inputs.rsp with the probe object. Verify both hashes in
receipt.json and check the link map. Sample `ArosPaSkippedBytes()` before
and after a timed loop to count the requested bytes whose kernel allocation
was skipped. This is a process-wide counter. Actual memory savings and
timing require target measurements against the same workload.

## QEMU checks

Use a disposable disk, the product repository's qemu-product-check and a
matched kernel and posixc pair. Qualify debug access first. Put Chrome,
cef-blink.library, v8.library and the support executables and libraries in
BROWSE:. Stage the matching .pak files, icudtl.dat and locales/en-US.pak
from src/out/chrome-arm64 there. The upstream CefBrowser test separately
expects the same assets under Developer:CEF. In the isolated test disk
copy them to BROWSE:CEF and assign Developer: to BROWSE: for that test.

```text
Stack 16777216
Assign LIBS: BROWSE: ADD
BROWSE:LoadCheck BROWSE:Chrome
BROWSE:LoadCheck BROWSE:cef-blink.library
BROWSE:V8Symbol
BROWSE:V8Real
BROWSE:Chrome --version
BROWSE:CefVersion
```

Check each command's completion, serial faults, the JavaScript results and
both version strings. In a separate fresh guest, repeat the stack and LIBS:
setup, then run the off-screen browser test.

```text
Assign Developer: BROWSE:
BROWSE:CefBrowser RAM:shot.ppm
```

Require the painted-and-closed marker and inspect the frame before claiming
a rendering pass. GPU acceleration, hardware boot, network access and
[Widevine playback](WIDEVINE.md) each need independent tests.

### Worker affinity on AArch64

Chromium 156 starts AROS workers through `ArosPlatformTaskStart` and V8
uses `ArosNativeTaskStart`. Both pass `NP_Affinity` to `CreateNewProcTags`.
Use `TASKAFFINITY_ANY` explicitly so a launcher confined to one CPU can
start workers eligible for all CPUs. Exec chooses placement. The main
thread keeps its original mask. Rebuild both `cef-blink.library` and
`v8.library` when changing the task launchers.

Run `build-probes` in the prepared workspace. Copy `probes/worker-affinity`
to a disposable guest as `VMWORK0:WorkerAffinity`. After SMP startup,
run the following from a Shell with single-CPU affinity on a system with
2 to 32 CPUs online.

```text
Stack 1048576
VMWORK0:WorkerAffinity
```

Require `WorkerAffinity PASS`, a stable parent mask and both worker masks
equal to the online mask. An early startup script may see only one CPU.
Also run `C:TaskAffinity LIST` while the browser is rendering a test page.
Check the renderer, compositor, GPU, IO and network tasks for the full
mask (03 with two CPUs, ff with eight). The CPU column is a snapshot.
Measure actual execution and latency under load separately.

## Interactive preview

Run the following commands at the workspace root after the links above.
The destination must be new. It includes the native Chromium client, CEFHost,
the engine, resources, launch scripts, licence texts and a SHA-256 manifest.
The standalone Chrome binary has a separate entry point and is unnecessary for
this test.

The licence texts go to `Notices`: Chromium, CEF, V8, the AROS Public License
of the port, LLVM for the libc++ inside the engine and, with the media
profile, the two of FFmpeg. `LLVM_LICENSE` names LLVM's text, which is in the
[libc++ archive](README.md#prepare-the-workspace) of the browser link. The
script stops before it creates anything when one of the texts is missing.
Keep the directory with every copy of the binaries.

`Notices` does not hold the licences of the projects bundled in Chromium
(Skia, ANGLE, ICU and others): this build has the sample credits page,
because `generate_about_credits` is off. Add them before you distribute a
build.

```sh
tar -xf /path/to/libcxx-20.1.0.src.tar.xz libcxx-20.1.0.src/LICENSE.TXT
export LLVM_LICENSE="$PWD/libcxx-20.1.0.src/LICENSE.TXT"
"$PORT/stage-cef-preview" "$build/support" "$build/engine/cef-blink.library" \
    "$build/v8/v8.library" "$build/preview"
(cd "$build/preview" && shasum -c preview.sha256)
```

Use a fresh AROS guest with the matching libraries, TrueType fonts and a
working TCP stack. Copy the preview directory to a writable volume. Assign
BROWSE: to that directory. Check the guest date and time before using HTTPS.

```text
Assign BROWSE: DATA:ChromiumPreview
Assign LIBS: BROWSE: ADD
Execute BROWSE:StartChromium https://example.com/
```

The launcher uses a single-process CEF host, software rendering and a
temporary profile in RAM:ChromiumPreview. The ARM64 build uses V8's interpreter
by default. Close the windows and run `BROWSE:CEFHostProbe stop` before
replacing the engine. Check the serial log for complete shutdown.

### Customized built-in element regression test

The cause is [a defect of Clang 20.1.0](README.md#the-clang-2010-static-table-defect):
in C++23 it gave the generated static HTML type table the addresses of the
reference variables that Blink exports, not of the qualified names they
refer to. Blink took these variables for qualified names when it registered a
customized built-in element. This caused an invalid read at `0x4040008` on
the first registration in the test VM. `blink-element-types.patch` resolves
the names while building the map. Bo Ståle Kopperud's port, which is built
with the fixed compiler, does without the patch. The test stays valid either
way.

In a temporary VM with loopback running, copy `ServeTags` from the support
build into `BROWSE:` and run the test with no other probe on port 19858.

```text
Run >NIL: <NIL: BROWSE:ServeTags
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

Check for `TAGTEST PASS` on the serial console or `PASS` on screen.
The page registers and instantiates customized button, video and div
elements and checks that extending an unknown tag raises
`NotSupportedError`. No media or account is required.

### First video capability query

On AArch64, CEFHost selects Chromium's in-memory video decode statistics
database for profiles under `RAM:` with
`--enable-features=MediaCapabilitiesWithParameters:db_in_memory/true`.
This avoids opening a LevelDB database on the first video capability query
in a temporary profile. Disk profiles keep Chromium's default behavior.

Copy `ServeTiming` from the support build to `BROWSE:` in a fresh VM with
loopback running. Start with an unused port 19858 and a fresh browser process
configured with a `RAM:` profile.

```text
Run >NIL: <NIL: BROWSE:ServeTiming
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

Compare the `TIMING cold` and `TIMING repeat` lines on the serial console
or read the page. Each round queries several configurations in parallel.
On a media build, check that the supported H.264 configurations return
promptly on the first round. Before the change the first round took about
ten seconds in QEMU. Check support separately for each configuration.
`TIMING done` indicates that all calls settled. The Widevine query only
requests key system access. This probe plays no video and requests no license.

### French keyboard regression test

The AROS Ozone backend uses the active keymap for printable characters.
It keeps the physical DOM code and copies the key history before replying
to Intuition so that a dead key can compose with the next letter.

In a temporary VM with loopback running, copy `ServeKeys` from the support
build into `BROWSE:`. Select French PC105 in the guest and open the local
test page. The server answers one request on port 19858.

```text
LoadKeymap pc105_f
Run >NIL: <NIL: BROWSE:ServeKeys
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

Focus the input and type `azerty@m.fréèçàê`. Use right Alt with the
0 position for @, Shift with the semicolon key for the period and the
circumflex dead key followed by e for ê. Check for `PASS` on screen.
The page compares the literal string locally. Use only this test string.

### Video regression test

Serve only the test files on the host. This generates a silent four-second
VP9 test clip at 24 frames per second. Install FFmpeg on the host for clip
generation. The guest uses its own decoder.

```sh
site=$(mktemp -d)
cp "$PORT/probes/playback.html" "$site/"
touch "$site/log"
ffmpeg -v error -f lavfi -i testsrc2=size=480x270:rate=24 -t 4 -an \
    -c:v libvpx-vp9 -pix_fmt yuv420p -g 24 "$site/video.webm"
```

For the [media profile](README.md#optional-avc-and-aac-build), generate
a fragmented MP4 in the same site directory. The page selects the MP4
source with `playback.html?mp4`.
It requests AVC baseline level 3.0 and AAC-LC. The video element is muted.
Check audio output separately.

```sh
ffmpeg -v error -f lavfi -i testsrc2=size=480x270:rate=24 \
    -f lavfi -i sine=frequency=440:sample_rate=48000 -t 4 \
    -c:v libx264 -profile:v baseline -level 3.0 -g 24 -pix_fmt yuv420p \
    -c:a aac -b:a 96k -movflags +frag_keyframe+empty_moov+default_base_moof \
    "$site/video.mp4"
```

Start the server from the same shell.

```sh
python3 -u -m http.server 19857 --bind 127.0.0.1 --directory "$site"
```

With QEMU user networking, run the launcher against the host loopback
gateway in the guest.

```text
Execute BROWSE:StartChromium http://10.0.2.2:19857/playback.html
```

Check the HTTP log for a positive `text-width`, a `presented-480x270`
callback and `ended` near four seconds with 96 frames. Record the dropped
count separately. The window should show the video, a green SVG circle,
the frame count and canvas text. Keep the screenshot, serial log, module
hashes and VM verdict together. For the off-screen client, also require
`CEF teardown returned` after the painted-and-closed marker.

The HTTP test exercises Media Source Extensions. Encrypted playback requires
a separate test on a secure origin with a compatible [CDM](WIDEVINE.md).
The preview contains no CDM.

## Timing in the guest

In a fresh VM with the same stack and LIBS: setup, run the timing probe
without other test workloads. The guest uses CLOCK_MONOTONIC.
EngineTime requests --jitless before V8 initialization through the pinned
engine ABI. It changes process-wide flags, so use an unused V8 instance.
The [JavaScript compiler](README.md#javascript-compiler) is measured in the
browser itself.

```text
BROWSE:EngineTime BROWSE:Chrome BROWSE:cef-blink.library
```

Record the first LoadSeg and the following four samples for each module.
Unload time is separate. This measures file access and relocation.
It excludes application initialization. The first V8Eval call warms the
context. Report the median of samples 1 through 9. Each evaluation checks
the sum of one million masked integers, including the cost of the V8Eval
call and result conversion. Report the VM configuration and avoid inferring
page load time or frame rate from this microbenchmark.
