# Chromium 156 on AArch64 AROS

This port starts from Terminills' Chromium 156 branch and adds the ARM64 parts.
Keep its source tree, SDK copy, output and runtime files separate from other
builds. The root `UPSTREAM.lock.json` and `patches/` belong to the older
Chromium 124 queue and do not apply here. For a Raspberry Pi, start with
[RASPBERRY-PI.md](RASPBERRY-PI.md).

## Inputs

* [Terminills’ queue](https://github.com/terminills/chromium-aros-patches/tree/a6d174dad3b31063dccf291086af64584d314821/upgrade/156)
  supplies Source793, Chromium 156.0.8078.96, V8 15.6.75.50, CEF and the
  22 repository patches. Use its snapshot manifest and PINS.
* [aros-web](https://github.com/terminills/aros-web/tree/e1a3322c4381522751a0f65040e7090ffd67555c)
  supplies the V8 library interface and current embedder. The GN templates
  derive from its native 156 configuration and the queue's ARM64 recipe.
* Use a private Developer and tools pair from the same AROS build. The first
  SDK snapshot was built from pomaros/aros-core at
  a3dc0819f53076302ee35fb9162c6f1cfc46eb90. Keep COMPOSED-BUILD.json
  alongside Developer. CORE names a local checkout containing that revision.
* The Mac ARM64 host uses GN 2599, Chromium's pinned Clang and Rust tools
  and the macOS SDK. The AROS compiler is Clang 20.1.0 with libc++.
  Use the Node, TypeScript, Rust source and other DEPS inputs matching this
  Chromium checkout, including its generated LASTCHANGE files.

## Prepared workspace

Run from the private build root. Set PORT to this directory, LLVM to the AROS
toolchain root, L to the local dependency directory containing clang156,
and GN to the host executable. Export these variables and SDK, TOOLS, CORE.
Use absolute paths without spaces. Place the queue export at queues, the
aros-web checkout at aros-web and the Chromium checkout at src. For each
snapshot repository, check out its exact base and apply its patch with
`git apply --index`. Mount the other checkouts at their paths under src.
Keep these changes staged and the local overlays unstaged. Populate
`src/third_party/dragonbox/src` from its DEPS gitlink before preparation.
V8 conversions.cc includes it directly on both host and target.
Populate `src/third_party/fxdiv/src` from its DEPS gitlink for pthreadpool.
For Dawn, unpack the CIPD package `infra/3pp/tools/go/mac-arm64` at
`version:3@1.26.6` into `src/third_party/dawn/tools/golang/mac-arm64`.
The Dawn script resolves the Go command directory against the same physical
checkout as its module root. FarmHash uses Clang's byte-swap builtins
with the AROS ARM64 little-endian configuration.
The base overlay uses the C++20 constexpr iterator form of iota and the
actual timeval seconds type for saturation and the maximum time sentinel.
On this SDK tv_sec is unsigned and time_t is signed.
Install the pinned TypeScript distribution directly under
`src/third_party/typescript/mac-arm64/src`. A symlink to a different
volume makes the compiler report external paths for its own lib.*.d.ts
files, which fail Chromium's dependency checks.
The Dawn generator compares resolved paths for imported Python modules
and declared inputs. This keeps its dependency checks active when Dawn
is symlinked from another volume.
For a symlinked DevTools checkout use a dedicated copy of the pinned
dependency. The esbuild overlay preserves source paths so the plugin can
find generated locales.js under the matching Chromium output directory.
Skia looks up SkUserConfig.h from the Chromium include root so that a
symlinked third_party/skia can live on another volume. Vector icon
painting passes an explicit SkPoint to optional::value_or because the
SDK libc++ cannot deduce a type from a brace initializer.
For the same reason the raster decoder checks for absent or empty spans
directly and the sign-in test helper supplies an explicit empty byte vector. The V8 overlay
limits the sanitizer callback headers to the Linux crash handler that uses
them. The AROS compiler keeps its sanitizer trap flags.
The bindgen overlay specifies the same target triple as the compiler.
Otherwise a Mac build can emit Mach-O link names in the Rust bindings
for the ELF allocator. Use the AROS SDK headers for those bindings.
Bindgen also needs the pinned Clang resource include directory for
stdarg.h when parsing dav1d and BoringSSL. The origin comparison overlay
compares the sole CSPSource member explicitly to avoid a Clang 20 crash
on the out-of-line defaulted equality operator.
The WebXR overlay defines the XRRigidTransform destructor in its .cc file,
where gfx::Transform is complete when libc++ instantiates the deleter.
Autofill, service workers and the profile network service spell out their
optional fallback types for the SDK's libc++.
WebID reads the nested federation entity through a const pointer while
the page owns it. This avoids cloning the entire metadata tree, which
would instantiate Mojo cloning for libc++ vector<bool> proxy references.

For a sparse source tree, include the policy YAML files under
`components/policy/resources/templates`, UI assets under `ui/resources`
and `ui/webui/resources`, and the D3 and Polymer bundles referenced in
generated WebUI GRIT parts. Follow component GRIT references outside the
resources directory too, including `components/local_state` and the HTML,
scripts, models and styles in `components/dom_distiller/core`.
Keep the `.hxx` headers under `third_party/hunspell/src/hunspell` with the
spell checker sources and include `third_party/hunspell/src/parsers/textparser.hxx`.
Include the bundled scripts from `third_party/readability/modded_src`
and audio files in `components/neterror/resources/sounds`. Ninja discovers
some of these inputs only after the first successful resource generation.

The browser overlay reads the numeric thread ID through `PlatformThreadId::raw()`
and uses PartitionAlloc’s own generated build flags for V8 heap ownership.
Preparation generates the Credentials interface from the pinned queue with
the matching `genmodule` and installs only the headers in the private SDK.
The target needs a compatible `credentials.library` and a usable keyring
for encrypted storage. The headers alone do not provide that service.

The browser uses Chromium's per-platform defaults for Ozone and Aura.
This enables both on AROS while keeping them out of the macOS host tools.
Host precompiled headers are disabled because this toolchain treats the
C++ header invocation with a module name as a module interface.
V8 declares its constant-initialized trap guard with constinit so Clang
can omit the optional TLS initializer lookup through the GOT. The native
AROS loader rejects GOT relocations in relocatable programs.

```sh
python3 "$PORT/prepare.py" --work "$PWD" --local "$L" --llvm "$LLVM" \
    --sdk "$SDK" --tools "$TOOLS"
python3 src/cef/tools/translator.py --root-dir "$PWD/src/cef"
python3 src/cef/tools/version_manager.py --update
python3 src/cef/tools/version_manager.py --check
"$PORT/build-probes" --rust
"$PORT/check-resident"
```

The native Chromium and V8 task adapters use the SDK's
`aros/crt_thread_context.h` to admit workers before they run user code.
On AROS run `worker-context /SYS/C/Execute` or pass any nonempty regular
file that the parent can read. The probe joins eight workers of each kind
and checks the parent after each pair. A failure mask reports successful
operations with bit 0 for inherited descriptor metadata, bit 1 for path
metadata and bit 2 for a separate open, read and close. A pass covers
worker file access. Browser profile persistence needs a separate launch,
shutdown and restart test.

Append `--check` to prepare.py to verify an existing setup. The script checks
the manifest digest, all patch digests, bases and staged Git trees. This check
does not inspect unrelated unstaged files or provision the DEPS checkout.
The Rust probe applies the pinned AROS standard library changes to the private
Chromium Rust toolchain. The CEF overlays refresh the AROS API hashes for
the native task handle and make the CEF command-line fallback weak so the
standalone browser can supply its own original arguments. The consumer test uses the V8 headers for the expected
version. Check the upstream patches again before moving these fixes forward.

Build [LinuxSO and the native probes](LINUXSO.md) with the pinned queue.
Install the verified header and archive in the private SDK before linking.

Generate the client import archives with `"$PORT/v8-imports"` and, if absent,
`"$PORT/egl-imports"` in the private SDK. These helpers require a matching
genmodule and headers. The resident check compiles the C++ bridge in a private
copy using the pinned aros-web embedder and checks the vector configuration.

For the ARM64 browser link, use the [LLVM 20.1.0 libc++ source archive](https://github.com/llvm/llvm-project/releases/download/llvmorg-20.1.0/libcxx-20.1.0.src.tar.xz).
The helper verifies its digest and builds the floating-point output routines
omitted by the AROS libc++ build, using the existing Ryu objects from the
toolchain. It adds the same seven Rust support units as the V8 test.
Keep the LLVM license and exceptions with distributed binaries. A second
run with `--check` compares the rebuilt archive with the installed one.

The ARM64 CEF browser is a test target because the complete CEF archive
depends on test support. Build the resident V8 import table from the same
updated `v8_function_imports.txt` as the browser. The additional libc++
names include both constructor variants where present in the engine.
The file trace wraps the SDK's public open and close symbols.

```sh
python3 "$PORT/build-browser-support.py" /path/to/libcxx-20.1.0.src.tar.xz
cd src
"$GN" gen out/v8-arm64 --root-target=//v8:v8_monolith --root-pattern=//v8:v8_monolith
"$GN" gen out/chrome-arm64 --root-target=//pomaros156:browser --root-pattern=//pomaros156:browser
ninja -C out/v8-arm64 -j 6 v8_monolith
ninja -C out/chrome-arm64 -j 3 obj/cef/libcef.a chrome:chrome
```

See [Native link and QEMU checks](NATIVE-LINK.md) for the final AROS modules.

## Optional AVC and AAC build

The default configuration keeps FFmpeg disabled. For a separate local build
with FFmpeg's H.264 and AAC decoders, use the same private SDK with the
[ARM64 LinuxSO archive](LINUXSO.md) installed. From the workspace root run

```sh
export AROS_CHROMIUM_PROFILE=media
python3 "$PORT/prepare.py" --work "$PWD" --local "$L" --llvm "$LLVM" \
    --sdk "$SDK" --tools "$TOOLS" --media
python3 "$PORT/prepare.py" --work "$PWD" --local "$L" --llvm "$LLVM" \
    --sdk "$SDK" --tools "$TOOLS" --media --check
(cd src && "$GN" gen out/media-arm64 --root-target=//pomaros156:browser \
    --root-pattern=//pomaros156:browser)
ninja -C src/out/media-arm64 -j 3 obj/cef/libcef.a chrome
```

Keep the variable set when building the clients, linking and staging the
preview. V8 still uses out/v8-arm64. Unset the variable to select the
default chrome profile. Use fresh output directories for each profile.
The ARM64 transform code loads a relocatable pointer to the mutable FFT
tables because DOS can place BSS independently from the instruction pages.
The profile keeps NEON enabled and does not include a CDM. Review codec
distribution rights before sharing a build.

## Runtime checks

Run `python3 "$PORT/build-thread.py"` from the workspace root to build an
independent V8 thread and TLS test. Use the product repository's QEMU
tools before testing identical binaries on hardware. Check the boot identity
before and after each hardware run. An ABI probe cannot establish JavaScript
execution, rendering, browser startup or CDM playback.

ANGLE uses Chromium's passthrough command decoder by default. On Apple M1
with the Vulkan backend, selecting passthrough restored the pixels from
`texImage2D(video)` with an unsized `RGBA` internal format. The
[playback probe](probes/playback.html) checks the texture, framebuffer blit
and shader sampling independently.

The probe also checks rejected redefinitions of immutable textures. Chromium
returned `INVALID_OPERATION` and changed the destination pixels in both an
AROS Vulkan run and a macOS Metal control run.

The browser needs a matching resident v8.library in addition to libv8.a.
Check the actual libc++ symbol imports against the resident exports and
qualify the executable memory hooks before enabling JIT on hardware.
Start JavaScript testing with the runtime flag --jitless. The ARM64 build
links LinuxSO. See [Widevine for ARM64](WIDEVINE.md) for CDM discovery
and the user-supplied files. No proprietary CDM is included.

The [ARM64 import test](IMPORTS.md) covers the first resolution and cached
dispatch for cppgc callers. Run `python3 "$PORT/build-js.py" --compile-only`
to compile the JS harness and platform context. After building the engine,
omit the option to link with the matching Rust archives and the seven
native support files from aros-web/libs/v8/engine/rust.
Install the executable as VMWORK0:V8Eval and run `Stack 4194304` in the
same shell before `VMWORK0:V8Eval`. With the default stack the test returned
a RangeError. With 4 MiB the same binary printed
`V8 15.6.75.50 JavaScript 42` in a two-CPU QEMU HVF guest on 20 December.
The binary SHA-256 was
`f84c506aa7bcfa600a21f22117aff9ed62d4b97e50ea9bfadeeef8953c0d7d79` and
the v8_monolith archive SHA-256 was
`f4128ac4106f1bbeba0e7afb980c22ebc6c6d416bb4a15d98871988c1af4122c`.
The direct test uses one thread and the interpreter. Qualify the resident
library separately before launching the browser.

## Match pthread to the guest

For the December 19 test image with posixc.library SHA-256
`548f90cd2054949f18c73c940e1e92f27e646cffeca24f71d1ecb71bc619a2c5`,
the SDK built at a3dc0819f53 expects a newer runtime. In QEMU,
Thread::StartSynchronously reached sem_wait and pthread_cond_timedwait,
then attempted to call the absent __posixc_signal_wait vector (830).
The four basic probes had passed without exercising this wait.

For diagnostic runs against that image, build-thread.py and build-js.py accept
`--link-sdk "$PWD/sdk5/Developer" --link-tools "$PWD/sdk5/tools"` with the
older SDK from ba27f26ac9ee9dbe9a95f30d652a5046ffacecb5. This keeps the
compile inputs intact. Replacing just libpthread.a produced the same thread
binary as the complete older link SDK, SHA-256
`60db8f3857a5a09fd34a0c907495150975f30bef0608e6ac21133ca49d0054ec`.
It passed eight thread and thread-local storage checks in QEMU and on
generation 27 hardware. Keep this override out of the product build.
Repeat the default link and guest tests together on the updated runtime.
