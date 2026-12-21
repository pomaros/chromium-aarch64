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

The only accepted GOT references here are absent weak C++ TLS initializers.
The browser and engine use LLD's resolved zero slots. The smaller resident
V8 link uses an aligned zero slot in BSS. Any other GOT use needs review.
These scripts depend on the exact toolchain, layout and upstream pins.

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

Run the following command at the workspace root after the links above.
The destination must be new. It includes the native Chromium client, CEFHost,
the engine, resources, launch scripts and a SHA-256 manifest. The standalone
Chrome binary has a separate entry point and is unnecessary for this test.

```sh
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

On AROS ARM64 the generated static HTML type table held addresses of
exported reference slots. Blink treated them as qualified names when
registering a customized built-in element. This caused an invalid read
at `0x4040008` on the first registration in the test VM.
`blink-element-types.patch` resolves the names while building the map.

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
A loop with default JIT settings hit a non-executable page in the test
guest. Keep the memory permissions intact and qualify JIT separately.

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
