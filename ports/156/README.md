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
  and the macOS SDK. The AROS compiler is Clang 20.1.0 with libc++. That
  release [gets some static tables wrong](#the-clang-2010-static-table-defect),
  and `prepare.py` tests the compiler for it.
  Use the Node, TypeScript, Rust source and other DEPS inputs matching this
  Chromium checkout, including its generated LASTCHANGE files.

## Prepare the workspace

The scripts expect a Mac with Apple silicon as the build host. On another host,
use Terminills' own build instructions and add the patches you need from here,
as the [Raspberry Pi page](RASPBERRY-PI.md) does.

1. Create an empty directory for the build and work from there. Use absolute
   paths without spaces.
2. Export these variables:

   | Variable | Points to |
   | --- | --- |
   | `PORT` | this directory (`ports/156`) |
   | `LLVM` | the AROS LLVM toolchain |
   | `L` | a directory with local dependencies, `clang156` among them |
   | `GN` | the `gn` executable of the host |
   | `SDK`, `TOOLS` | the AROS Developer directory and the host tools of the same build |
   | `CORE` | a checkout of pomaros/aros-core |

3. Put the sources in place:

   | Directory | Content |
   | --- | --- |
   | `queues` | Terminills' chromium-aros-patches |
   | `aros-web` | Terminills' aros-web |
   | `src` | Chromium |

4. For each repository in `queues/upgrade/156/snapshot/PINS`, check out the base
   revision named there and apply its patch with `git apply --index`. Leave these
   changes staged. `prepare.py` adds ours unstaged on top, so the two stay apart.
5. Add the dependencies that Chromium's own tools would have fetched:
   - `src/third_party/dragonbox/src` and `src/third_party/fxdiv/src`, from the
     revisions in DEPS.
   - Go for Dawn: the CIPD package `infra/3pp/tools/go/mac-arm64` at
     `version:3@1.26.6`, in `src/third_party/dawn/tools/golang/mac-arm64`.
   - The pinned TypeScript, directly in `src/third_party/typescript/mac-arm64/src`.
     A symlink to another volume does not work here.
   - If DevTools is a symlink, a copy of the pinned checkout used for nothing else.
6. Run the commands below. `prepare.py` checks every revision and digest first
   and stops on the first difference.

If you work with a sparse Chromium checkout, read
[the files that are easy to miss](#files-a-sparse-checkout-needs) first.

```sh
python3 "$PORT/prepare.py" --work "$PWD" --local "$L" --llvm "$LLVM" \
    --sdk "$SDK" --tools "$TOOLS"
python3 "$PORT/build-fontconfig.py" "$L/fontconfig-2.16.0.tar.xz"
python3 src/cef/tools/translator.py --root-dir "$PWD/src/cef"
python3 src/cef/tools/version_manager.py --update
python3 src/cef/tools/version_manager.py --check
"$PORT/build-probes" --rust
"$PORT/check-resident"
```

`build-fontconfig.py` puts `libfontconfig.a` and its headers in the private SDK.
The archive comes from
<https://www.freedesktop.org/software/fontconfig/release/>, and
`fontconfig-2.16.0-aros.diff` is the patch of the AROS contrib tree. An SDK
with its own fontconfig does not need this step.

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
Keep the LLVM license and exceptions with distributed binaries:
`libcxx-20.1.0.src/LICENSE.TXT` in the same archive has the text, and
[the preview](NATIVE-LINK.md#interactive-preview) takes it from there. A second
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

## Why the patches exist

Most of them adapt Chromium to the SDK's libc++ and to Clang 20.

| Area | Reason |
| --- | --- |
| Dawn | Its scripts compare resolved paths, so that a checkout reached through a symlink keeps its dependency checks |
| FarmHash | Uses Clang's byte-swap builtins, little-endian ARM64 |
| base | C++20 constexpr iterator form of `iota`, and the real type of `timeval` seconds: `tv_sec` is unsigned here and `time_t` is signed |
| Mojo | Names the element type when it clones an array. The elements of a libc++ `std::vector<bool>` are proxy objects, and the clone of a proxy does not compile. From Bo Ståle Kopperud's port |
| Skia | Finds `SkUserConfig.h` from the Chromium include root, for a symlinked checkout. Vector icons pass an explicit `SkPoint`, because libc++ cannot deduce it |
| Raster decoder, sign-in, autofill, service workers, profile network service | Spell out optional and empty fallback types for libc++ |
| DevTools | Keeps source paths, so that the bundler finds the generated `locales.js` |
| V8 | Sanitizer callback headers only in the Linux crash handler that uses them. The trap guard is `constinit`, which avoids a GOT lookup that the AROS loader rejects |
| bindgen | Same target as the compiler. Otherwise a Mac build writes Mach-O names into the Rust bindings. It also needs the pinned Clang resource directory for `stdarg.h` |
| CSP origin comparison | Avoids a Clang 20 crash |
| WebXR | Destructor in the .cc file, where `gfx::Transform` is complete |
| WebID | Reads the nested entity through a pointer instead of cloning the tree |
| Browser | Reads the thread number through `PlatformThreadId::raw()`, and uses PartitionAlloc's own build flags for V8 heap ownership |
| Host tools | No precompiled headers: this toolchain takes the C++ header call for a module |
| Fonts | Page fonts, fallbacks and the list of installed fonts come from fontconfig. Skia's directory loader offers no font for a character that the page's own font lacks: Greek, Cyrillic, Chinese, Japanese, Korean, Arabic, Hebrew and emoji showed as boxes, and `monospace` was proportional. The fonts are those of `Fonts:TrueType`; the configuration is `Fonts:fontconfig/fonts.conf` where a system has one, otherwise a built-in one with its cache in `HOME:.cache/fontconfig`. From Bo Ståle Kopperud's port |
| Ozone windows | Intuition windows are opaque, so `IsWindowCompositingSupported()` answers no, also when the GPU draws. The question is whether windows can be translucent: after a yes, menus get rounded corners and a shadow margin, which would show as a filled border. From Bo Ståle Kopperud's port |

Ozone and Aura follow Chromium's defaults for each platform, which turns them on
for AROS and leaves them off in the Mac host tools.

`prepare.py` generates the Credentials interface from the queue and installs its
headers in the private SDK. Encrypted storage also needs `credentials.library`
and a usable keyring on AROS.

## The Clang 20.1.0 static table defect

Clang 20.1.0 compiles a pattern wrongly that Blink uses in many places, and
gives no warning. In C++23, a static table that takes the address of a
reference declared `extern const T&` gets the address of the reference
variable, not of the object it refers to. Blink declares its tag, attribute
and event names that way and keeps tables of their addresses, and Chromium 156
is compiled as C++23. Code that reads such a table takes a pointer for a name:
comparisons never match, and some reads crash. A local reference bound to
such a name (`const T& local = kName;`), a constant pointer and a local array
of such addresses go wrong in the same way, and so does a reference that the
same file initialises when the program runs. Direct uses are correct, and so
are C and C++20.

[clang-20.1.0-p2280-static-init.diff](clang-20.1.0-p2280-static-init.diff)
fixes the compiler. It is Bo Ståle Kopperud's work: the two hunks are an
unchanged copy from [his port](RASPBERRY-PI.md#a-build-from-the-aros-tree),
which names the defect as P2280 in Clang 20.1.0, LLVM PR 129952. They change
`clang/lib/AST/ExprConstant.cpp`. Apply the file with `patch -p1` in
the directory of the LLVM sources that holds `clang`, or with `patch -p2` in
the separate `clang-20.1.0.src` archive, and rebuild Clang. Then build the
browser again from the start, in new output directories. The compiler used
for this repository does not have the fix yet: the browser described here
comes from the unfixed compiler and the workarounds below.

[probes/clang-p2280.cpp](probes/clang-p2280.cpp), his as well, shows the
defect in six lines. `prepare.py` compiles it as the browser is compiled:

```sh
"$LLVM/bin/clang++" --target=aarch64-unknown-aros -std=c++23 -O1 -S -emit-llvm \
    -o - "$PORT/probes/clang-p2280.cpp"
```

A compiler with the defect writes the table as a constant, and the output
contains `ptr @ref }`. `prepare.py` then prints a warning and goes on, with and
without `--check`. His build stops at this point. The probe covers the static
table only.

### The workarounds

Seven patches avoid the defect, one place at a time. Keep them until a browser
from a fixed compiler has passed the
[customized built-in element test](NATIVE-LINK.md#customized-built-in-element-regression-test).

| Patch | Place | What it does |
| --- | --- | --- |
| `blink-tag-factory.patch` | The generated element factories | Enters each tag while the map is built, without the static table |
| `blink-element-types.patch` | The generated HTML element type map (`kTags`) | The same for the type of each tag |
| `blink-attribute-triggers.patch` | `AttributeTriggers` in `html_element.cc` | A constructor, so that the table is filled when the program runs |
| `blink-no-event.patch` | `kNoEvent` in `html_element.cc` | A null atom of its own. Without it, ordinary attributes look like event handlers |
| `blink-svg-names.patch` | The attribute list in `svg_element.cc` | An entry type with a constructor |
| `blink-animation-atoms.patch` | Three local references in `animation.cc` | Copies the event name |
| `blink-canvas-atom.patch` | A local reference in `canvas_font_cache.cc` | Copies the font family name |

### What stays wrong without the fix

Eleven more source files are known to be compiled wrongly, and no patch here
covers them. They were found in the objects of one build and checked a second
time, `ax_object_cache.cc` in the source only. The consequences come from
reading the code, and none was watched in a running browser. Paths are below
`third_party/blink/renderer`.

| File | Consequence |
| --- | --- |
| `core/sanitizer/builtins_default.cc` and `builtins_baseline.cc`, both generated by `builtins_generate_config.py` | `element.setHTML()` and `Document.parseHTML()` with the default configuration match no element and no attribute. The baseline list of script-capable elements and event handler attributes that the safe methods always remove does not match either |
| `platform/loader/fetch/fetch_utils.cc` | `fetch()`, `Request` and `XMLHttpRequest.open()` do not put `get`, `post`, `put`, `delete`, `head` and `options` in upper case: a page that writes `method: 'post'` sends it in lower case |
| `core/css/ua_counter_style_map.cc` | The `disc`, `circle` and `square` list bullets are not recognised as predefined symbol markers and take the path of text markers |
| `core/svg/svg_animate_element.cc` | SMIL animation of CSS presentation attributes such as `fill`, `opacity`, `stroke-width`, `visibility` and `font-size` does not find the type of the property |
| `core/trustedtypes/trusted_type_policy_factory.cc` | Under `require-trusted-types-for`, `setAttribute` is not recognised for `embed src`, `iframe srcdoc`, `object codebase`, `object data`, `script src` and the SVG `script href`, and `trustedTypes.getAttributeType()` returns null for them |
| `platform/network/http_parsers.cc` | `Response.formData()` and `Request.formData()` lose the `Content-Disposition` and `Content-Type` of each part of a multipart body. A crash is possible |
| `core/editing/commands/delete_selection_command.cc` | In editable text, deleting a selection inside `b`, `strong`, `i`, `em`, `u`, `s`, `strike`, `sub` or `sup` does not keep that style for the text typed next |
| `core/accessibility/ax_utilities_generated_attributes.cc`, generated from the template of the same name | ARIA attributes are classified wrongly when the accessibility tree is built |
| `core/accessibility/ax_object_cache.cc` | `AXObjectCache::IsInsideFocusableElementOrARIAWidget` ignores its nine ARIA attributes |
| `core/dom/events/event_target.cc` | Fifteen use counters are never recorded. Nothing visible |

A search by the names of Blink's references cannot find every case, so the
list may be incomplete. Only the fixed compiler covers them all.

## Files a sparse checkout needs

- The policy YAML files under `components/policy/resources/templates`.
- UI files under `ui/resources` and `ui/webui/resources`, with the D3 and Polymer
  bundles named in the generated WebUI GRIT parts.
- Component GRIT references outside the resources directory, among them
  `components/local_state` and the HTML, scripts, models and styles in
  `components/dom_distiller/core`.
- The `.hxx` headers under `third_party/hunspell/src/hunspell`, and
  `third_party/hunspell/src/parsers/textparser.hxx`.
- `third_party/readability/modded_src` and `components/neterror/resources/sounds`.

Ninja finds some of these only after the first successful resource step.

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
Check the actual libc++ symbol imports against the resident exports. The
ARM64 build links LinuxSO. See [Widevine for ARM64](WIDEVINE.md) for CDM discovery
and the user-supplied files. No proprietary CDM is included.

### JavaScript compiler

`v8-aros-jit.patch` lets V8 compile JavaScript and WebAssembly to machine
code. Chromium gives V8 its memory through PartitionAlloc, and that memory is
never executable on AArch64 AROS. The patch asks the kernel for the pages that
hold code and leaves all other memory to Chromium.

Link `workbench/libs/v8/v8_aarch64.c` from
[pomaros/aros-core](https://github.com/pomaros/aros-core) into `v8.library`:
it contains the calls to the kernel. V8 asks the kernel at startup whether it
has executable pages (`AROS_APPLE_KATTR_JIT_MODE`) and stays an interpreter
when it has none, without WebAssembly. A kernel for another machine has to
provide the same service to get the compiler.

On a MacBook Air M1, seven small loads went from a geometric mean of 40.9 ms to
3.9 ms. A tree prepared before 24 December still has the older overlay that
forced the interpreter: restore `gin/v8_initializer.cc` before running
`prepare.py`, then rebuild V8 and `gin`.

### Window scale

`window-changes.patch` makes the window itself grow for full screen and shrink
back, leaves out frames that were drawn for its old size, and changes the pointer
in one step, without the configured one in between.

`scale-aware.patch` declares the browser window scale aware
(`WA_ScaleAware`) and uses the screen's scale as Chromium's device scale.
Without it, Intuition keeps a private copy of the window and copies every frame
to the screen in the input task, a quarter of a core at 60 frames per second.
It needs an Intuition with these tags, and a `layers.library` from 24 December
or later: older ones stop refreshing the windows behind one that is moved while
hidden.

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
