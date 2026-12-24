# LinuxSO and LinuxHost on AArch64

Chromium loads a shared object in the browser process. The object can call
native callbacks and use the loader's TLS and relocation shims. LinuxHost
runs a separate Linux executable in a restricted domain. The musl build used
for Wine sends requests to a controller through the domain service mailbox.
A raw Linux SVC fixture cannot replace that musl test. Keep the two execution
paths independent and exercise both on the same VM kernel.

## Build from the prepared workspace

Use the environment in [README.md](README.md). GLIBC is the Linux ARM64
sysroot with usr/include from Chromium's bullseye_arm64 entry in
src/build/linux/sysroot_scripts/sysroots.json. MUSL is the served ARM64
sysroot built for LinuxHost. Both arguments are optional. Omitting GLIBC
skips the two glibc ABI fixtures. Omitting MUSL skips the LinuxHost probe.

```sh
out="$PWD/linuxso-arm64"
python3 "$PORT/build-linuxso.py" "$out" --glibc "$GLIBC" --musl "$MUSL"
```

Use a new output directory. The script replays just compiler/linuxso from
the four upstream patches, verifies all 22 files against the pinned replay
manifest and applies the local changes. Besides the archive it builds the
probes and `LinuxSO`, a command that loads a module and calls its functions.
Pass `--no-page-protect` for a kernel without a page protection call, see
[Raspberry Pi](RASPBERRY-PI.md). The upstream kernel patch targets
another runtime. The common VM kernel hook is in pomaros/aros-core commit
721da96163. The build does not modify the SDK. After testing, install into
the private SDK copy used by the Chromium ARM64 graph.

```sh
cp "$out/compiler/linuxso/linuxso.h" "$SDK/include/"
cp "$out/liblinuxso.a" "$SDK/lib/"
```

* Use DOS Open, Seek and Read with a private file handle for native volume
  paths such as `BROWSE:CEF/module.so`. DOS offsets here are signed 32-bit.
  POSIX paths continue through open and pread.
* Provide glibc's `program_invocation_short_name` and `__stack_chk_guard`
  data symbols. The loader seeds the latter once with host entropy. If
  initialization fails, the guard stays unavailable and the required import
  fails. The guest stack failure handler still aborts.
* Require a probe result of exactly 1. The VM returns -1 for an unclaimed
  service. A truth test would mistake that for support.
* Compile the syscall translation unit with Clang's -mgeneral-regs-only.
  The assembly trampoline saves the SIMD state.
* Use LSO_LLVM_UNWIND to register and deregister individual frame description
  entries through LLVM libunwind. The default libgcc path stays available.
* Use LSO_PAGE_PROTECT on the VM. Allocate image pages RW, relocate, clean
  the instruction cache and change executable pages to RX before constructors.
  Refuse a page shared by executable and writable segments. This covers the
  ELF image, with no change to the guest mmap implementation.

* Resolve indirect functions (`R_AARCH64_IRELATIVE`) once the text is
  executable, with the CPU capabilities the guest reads through getauxval.
* Reserve large address ranges through `KrnAllocPages` with `MEMF_RESERVE` when
  the kernel has it. Memory is attached when the guest asks for access. Other
  kernels keep the upstream method, within the first 512 GiB on AArch64.

## M1 regression, 24 December 2026

The archive with all patches passed on a MacBook Air M1: `probe` with raw,
glibc-data, glibc-calls, relr and random, `concurrent` with raw and tls-only,
and `reject` with missing and wx. Google's Widevine module 4.10.3112.0 loaded,
initialized and closed with `LinuxSO` in the build before `linuxso-window.patch`,
which does not change the path this kernel takes. The kernel's 64 GiB window
holds one such module at a time: close the browser before this test.
libunwind prints `bad fde` lines for the small fixtures. The tests pass
regardless.

## VM regression, 20 December 2026

The product bundle checks passed before testing the kernel change. Use
qemu-product-check in isolated HVF guests with two CPUs and 3072 MiB.
The test kernel used core base 7d5d8f12bd and the runtime change committed
as 721da96163. Both guests used the same updated posixc.library. The image
SHA-256 was 12b8282368db62b3c8782a9bb5ea1d99caaba7d303838d4299168659e3e62ab7.
Rebuild LinuxHost from wincompat-aros 8f910c0 with the VM's matching headers
and SDK. The old November executable crashed at startup with both kernels.
Build NativeSvc as described in developer/debug/test/kernel/native_svc.
Copy the binaries and fixtures to VMWORK0 and name musl-host there as host.

On the original kernel, `Reject VMWORK0:raw.so SVC` reported the missing
hook. The LinuxHost test below succeeded on both kernels. On the modified
kernel these commands passed in sequence in one boot.

| Command from VMWORK0 | Verified result |
| --- | --- |
| NativeSvc | Decline, accept and remove a native handler |
| Probe VMWORK0:raw.so | GPRs, SIMD, flags and ENOSYS |
| Probe VMWORK0:gnu.so | GNU hash, constructors, TLS, pthreads, stat and destructor |
| Probe VMWORK0:sysv.so | Same checks with SysV hash |
| Concurrent VMWORK0:raw.so 20 | Four threads, 80 load/call/close cycles |
| Concurrent VMWORK0:tls-only.so 1 | Four threads, first-use TLS |
| Reject VMWORK0:missing.so intentionally_missing_symbol | Missing symbol reported |
| Reject VMWORK0:wx.so writable | Writable executable page rejected |
| LinuxHost --served --root VMWORK0: --log VMWORK0:lx.log -- /host | Type VMWORK0:lx.log prints LINUXHOST PASS. PID, thread creation, join, TLS and write passed. |

Two clean builds produced byte-identical copies of the archive and all ten
test binaries and fixtures. Archive SHA-256 was
a9a8426eea8448a313ab008678096c47983f28a4f97c31714dd8f098d8e1f649.
The SDK6 V8 thread test also passed 8/8 on this VM configuration.

The tests cover sequential coexistence. They do not establish simultaneous
Wine and browser execution, full browser parity, hardware behavior, CDM
playback or C++ exception propagation across the guest boundary. Clang
rejected -mtls-dialect=trad on this target, so the traditional TLS variant
remains untested.

## ARM64 browser loader regression check

The December 21 VM run used two CPUs and 4096 MiB. Rerun the raw probe
with both `VMWORK0:raw.so` and `/VMWORK0/raw.so` and check for two passes.
Run `Probe VMWORK0:glibc-data.so` to verify both data imports using a
freestanding Linux library compiled with stack protection. This test
requires no vendor files. Run `Probe VMWORK0:glibc-calls.so` to exercise
the additional C locale, allocation, file, formatting, checked jump and
ELF enumeration calls. The program header callback sees LinuxSO modules
and can stop enumeration by returning a nonzero result. The implementation
retains these modules while the callback runs outside the registry lock.
Checked format calls reject count conversions. Checked jumps expect a
saved AROS AArch64 context on the current task stack.

Run `Probe VMWORK0:relr.so` to check a Linux library linked with
`--pack-dyn-relocs=relr`. The loader applies explicit offsets and successive
63-word bitmaps before RELA. It checks mapped ranges and writable segments.
The probe verifies 160 pointers during initialization and reports successful
finalization on unload.

Run `Probe VMWORK0:random.so` to check two 513-byte reads, descriptor
duplication, close-on-exec flags and rejection of a closed descriptor.
LinuxSO handles up to 16 simultaneous read-only random-device descriptors
in its own namespace. Each read calls the same host entropy function as
the Linux getrandom syscall. Guest descriptor numbers are private to the
shim and must never be passed to a native fd_set or native POSIX calls.
This interface covers read, close, fstat and the tested fcntl operations.
It does not support polling the random device.

Repeat the GNU hash, SysV hash, concurrent load, first-use TLS and both
rejection cases above. Check each result in the transcript. Require eight
probe passes, two concurrency passes and two expected rejections with no
failures. All twelve commands passed.
Two clean builds with the optional glibc tests produced identical
liblinuxso.a archives with SHA-256
`2f3c6c9cd33337d5118e7ce1100bcf183aebcb430e6a97a3e21d1ac4088cb2e7`.
