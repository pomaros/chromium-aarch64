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
ninja -C src/out/chrome-arm64 -j 3 obj/cef/libcef.a chrome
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
