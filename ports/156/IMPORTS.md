# AArch64 V8 imports on Chromium 156

The first call through a v8.library import runs the resolver. The resolver
uses the ordinary AAPCS64 calling convention. A caller of a Clang
`preserve_most` function can keep live values in x9 through x15 across that
call. The original resolver path saved x0 through x8 and LR, leaving x9 through
x15 exposed. Cached calls go directly to the target. Several cppgc functions
in v8/include/cppgc/internal/gc-info.h use V8_PRESERVE_MOST.

The downstream change in [v8-preserve-most.patch](v8-preserve-most.patch)
saves the seven registers around the resolver. The stack stays 16-byte aligned.
The cached dispatch and the x64 generator stay unchanged. The change adapts
the register preservation fix from the older queue to the emitter shipped in
the 156 snapshot.

## Reproduce

Run `"$PORT/build-tramp" probes/tramp-original` from the prepared workspace
before applying this overlay, and repeat with a fresh output directory after
applying it. Use the same AArch64 SDK and LLVM inputs for both builds.
The test uses the actual ARM64 generator with five imports and the existing
C and assembly probe. The test resolver deliberately overwrites volatile
registers. Run Tramp in a disposable guest. Expect exit 0 and
`[TRAMP] result=PASS`.

| Build | First call failure mask | Cached call failure mask | Result |
| --- | --- | --- | --- |
| Source793, QEMU HVF, two CPUs | 0xfe | 0x0 | Exit 20 |
| Corrected, same QEMU image | 0x0 | 0x0 | Exit 0 |
| Corrected, M1, generation 27 | 0x0 | 0x0 | Exit 0 |

Integer, floating point, indirect result, variadic and resolution count checks
passed in all three runs. The full manifest produced 842 global text symbols
in the corrected ARM64 object. The x64 assembly compared byte for byte equal
before and after. The test exercises the calling convention with a controlled
resolver. Matching all libc++ imports to the resident engine requires the
actual consumer and engine builds.

| Input | SHA-256 |
| --- | --- |
| QEMU image | `12b8282368db62b3c8782a9bb5ea1d99caaba7d303838d4299168659e3e62ab7` |
| Original probe | `979f1de5238e0b1c395c53f420ed3292e9aec912ca6f72a210f9a18c7094c323` |
| Corrected probe on both targets | `7f4ff179243679b5c4376710848be57f1059249ce6b219133de6fa4a9bd9260d` |
