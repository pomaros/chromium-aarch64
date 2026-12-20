# AArch64 Chromium for AROS

Downstream AArch64 work built on [Terminills’ Chromium patch queues](https://github.com/terminills/chromium-aros-patches) and [aros-web](https://github.com/terminills/aros-web). Their port and original contributors remain the upstream foundation. The baseline remains Chromium 124. See the [isolated Chromium 156 port](ports/156/README.md) for its own source pins, build steps and runtime checks.

This repository owns our downstream patches, build integration, packaging and debugger-assisted qualification. The common operating system belongs to [pomaros/aros-core](https://github.com/pomaros/aros-core). Physical Apple drivers and firmware are outside this repository. AROS is a distinct target with its native operating-system interfaces.

## Source inputs

`UPSTREAM.lock.json` records exact upstream inputs and the candidate common core. Fetch sources separately; this repository does not vendor a Chromium checkout or build outputs. The ordered upstream queues and their dependency bases are defined by the pinned upstream repository’s `PINS`, `EXPORT.json` and `series` files.

`patches/queue/` contains downstream additions by component. `patches/standalone/` contains separate dependency patches; these are not automatically concatenated with an upstream queue. The manifest records exact bytes, not proof that every patch replays or that the browser works.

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

## Qualification and migration

This initial snapshot contains reviewed generic patches. The import-probe builder is available; complete pinned queue replay, browser build commands, browser runtime and application GPU acceptance are pending. It is not a browser release. Generic probes and launch tooling live here; platform-specific JIT hooks and target control stay with their platform owner. Dependency preparation must follow the pinned upstream sources; exploratory fetch-and-guess scripts are not a supported build procedure. No complete build or runtime qualification is claimed by this repository’s initial commit.

Run `python3 tools/verify-patches.py` to verify patch hashes and the declared patch inventory. Build and runtime evidence must retain source, SDK, binary and debugger identities separately.

## Licensing

Original repository tools and metadata are MIT, Copyright (c) 2026 John Knipper. Patches retain their original notices and the licences of the projects they modify; the MIT licence does not relicense Chromium, V8 or other dependency code. See [NOTICE.md](NOTICE.md).
