# Tools and the Chromium 124 queue

The first port in this repository was Chromium 124. Its patches are still in
`patches/`, and [UPSTREAM.lock.json](../UPSTREAM.lock.json) records the exact
sources they apply to. Current work is on [Chromium 156](../ports/156/README.md),
which does not use them.

`patches/queue/` holds additions by component, `patches/standalone/` separate
dependency patches. `python3 tools/verify-patches.py` checks the hash and the
list of patches. It does not build anything.

[install-widevine](install-widevine/InstallWidevine.c) is current: see
[Widevine for ARM64](../ports/156/WIDEVINE.md).

## Resident V8 buffer ownership

Chromium queue patch `0706-aros-preserve-native-v8-buffer-ownership.patch`
requires the paired allocation/free vectors in `v8.library` 1.3. Apply
`patches/standalone/aros-web-v8-buffer-ownership.patch` to the pinned aros-web
revision before building that resident library. The manifest records its base
and source revision. The browser and resident must be built and qualified as a
pair; an exact patch replay does not establish runtime ownership correctness.

## Import trampoline probe

Build the five-import ABI probe with explicit guest SDK and Chromium emitter inputs:

```sh
python3 tools/build-import-tramp-probe artifacts/import-probe \
  --sdk /absolute/path/to/configured/AROS/Developer \
  --chromium /absolute/path/to/prepared/chromium/src
```

`--generator` selects an emitter directly instead of a Chromium checkout.
`--crosstools`, `--generated-include` and `--host-tools` select other toolchain
inputs explicitly. The output directory must be new. A manifest retains input,
command and binary identities. Build success does not constitute guest execution.

## Standalone Dawn configuration

Generate arguments with an explicit matching SDK and its host tools:

```sh
python3 tools/configure-dawn /path/to/dawn/out/aros-arm64 \
  --sdk /path/to/configured-sdk/AROS/Developer \
  --host-tools /path/to/configured-sdk/host/tools \
  --crosstools /path/to/aros-crosstools
```

The output directory must be new. `args.gn` selects the Vulkan-only AArch64 AROS
configuration; `inputs.json` records compiler, startup, host-tool and template
hashes. No historical SDK is selected implicitly. This command configures
arguments only: dependency preparation, pinned patch replay, build, AROS-native
Vulkan loader integration and runtime qualification are separate requirements.
The template is not evidence that WebGPU or application GPU acceleration works.

## ANGLE probe

`tools/build-angle-probe OUTPUT` compiles the native EGL vector adapter and
ANGLE exercise, links the exact objects named by ANGLE's `angle_probe.rsp`,
and checks for recursive EGL symbol binding and unsupported GOT relocations.
Select every build input explicitly:

```sh
SDK=/path/to/AROS/Developer TOOLS=/path/to/host/tools \
CT=/path/to/aros-crosstools/bin ANGLE=/path/to/prepared/angle \
ANGLE_OUT=/path/to/angle/out/aros-arm64 tools/build-angle-probe artifacts/angle-probe
```

OUTPUT must be new. ANGLE's `args.gn` must select the same SDK. The shared
`tools/aros-relocatable.lds` coalesces executable and constant sections during
both relocatable pre-link and final AROS link. Successful construction proves
neither EGL runtime behavior nor browser GPU acceleration.

## Independent veneer verification

`tools/check-veneers BEFORE AFTER` independently checks the AArch64 range-extension
pass against its unmodified relocatable input. Link with
`AROS_LINK_KEEP_UNVENEERED=1` to retain that input, then run:

```sh
python3 tools/check-veneers out/aros-arm64/chrome.unveneered out/aros-arm64/chrome
```

The checker requires inserted islands, verifies their branch-over instructions,
checks symbol movement and resolves the original PC-relative code references.
Exit 0 and `result=PASS` establish that comparison only; they do not establish
loading or execution on AROS.

## Generic probes and V8 SDK

`probes/` owns the AROS loader, POSIX, EGL, V8 and Chromium base regression
sources, plus the detached launcher and requester helper used in application
fixtures. Build against an explicitly selected SDK. Retaining a probe source
does not qualify its scenario on a different runtime or architecture.

`tools/v8/install-v8-sdk V8SRC V8OUT DEST` copies V8's headers, generated
configuration headers and monolithic archive into a new SDK directory. It
refuses an existing destination. `tools/v8/args-aros-arm64.gn` is a V8 argument
template whose toolchain paths must be supplied for the selected SDK.

`tools/vm-chrome-run` uses explicit CHROME_DISK, CHROME_MOUNT, NO_REQUESTERS
and QEMU_PRODUCT_CHECK inputs. It clones the immutable fixture master and
preserves the selected production checker's exit status. The checker owns
runtime qualification; the wrapper does not provide an alternate VM backend.

Run its host boundary regressions with:

```sh
python3 -m unittest discover -s tests
```
