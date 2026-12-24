# Widevine on AArch64

Sites with protected video need Widevine, a module that belongs to Google. Its
licence forbids redistribution: none is included here, and none may be added to
an image or a package. Each user fetches it from Google.

## Install the current module with one command

`InstallWidevine` ([source](../../tools/install-widevine/InstallWidevine.c))
runs on AROS. It asks Google's component update service, the one Chrome uses,
for the current Linux ARM64 module, downloads it from Google (20 MB), checks
the SHA-256 given by the service and writes the `WidevineCdm` directory. It
needs `C:curl`. The argument is the browser's profile directory, the first
argument of `CEFHost`. `CHECK` prints the version on offer and changes nothing.

```text
Stack 1000000
InstallWidevine DATA:Chromium/Profile
```

Restart the browser afterwards. The module is byte-identical to the one in
Chrome for Linux ARM64, described below, and has the same requirements.

## Where it goes

`InstallWidevine` writes this tree in the profile directory, where Chrome for
Linux also keeps the module it downloads. An update of the browser then leaves
it alone. The port looks there first, then in the assets directory, the one
that holds `resources.pak`: engines built before 24 December 2026 look only
there.

```text
WidevineCdm/
  manifest.json
  _platform_specific/
    linux_arm64/
      libwidevinecdm.so
```

The port first checks Chromium's generated native directory
`_platform_specific/aros_arm64`, then `linux_arm64`. Keep only one copy
to avoid shadowing a newer CDM. Restart the browser after installation.
The [upstream x64 example](https://github.com/terminills/chromium-aros-patches/tree/chromium-156-aros-cef/upgrade/156/evidence/widevine693)
uses a different CPU and directory. LinuxSO provides loading on ARM64.
Verify the manifest, module load and a licensed playback test separately.
The switch `enable_widevine=true` alone does not establish any of these.

## What works

On 24 December 2026 a MacBook Air M1 running PomAROS natively played the
encrypted test stream below for its 60 seconds with this module: AVC and AAC,
480 x 360, licence accepted, 1,500 frames, none dropped. The host ran with
`--platform linux`. Without this option sites see an unknown system.
`cdm-in-process.patch` lets several sites use the module at the same time. In
single process mode Chromium runs one utility service at a time, so the
second site waited for ever in `createMediaKeys` while the first held its keys.
The same day Disney+ played a film on that machine, with picture and sound,
in a subscriber's own session. Other services have not been tried.

## The same module from the Chrome package

Since the summer of 2026 Google publishes Chrome for Linux ARM64, and its
package carries a current module (4.10.3112.0 in Chrome 159). It needs a
LinuxSO with `linuxso-irelative.patch` and `linuxso-reserve.patch`: the module
selects code for the CPU through R_AARCH64_IRELATIVE, and reserves 32 GiB of
address space before it uses any. Only the `WidevineCdm` directory is taken.
Its LICENSE forbids redistribution, so every user fetches it from Google.

```sh
mkdir chrome && cd chrome
curl -fSLO https://dl.google.com/linux/direct/google-chrome-stable_current_arm64.deb
tar -xOf google-chrome-stable_current_arm64.deb data.tar.xz |
  tar -xJf - --strip-components 4 ./opt/google/chrome/WidevineCdm
```

The result has the layout described above and is copied to the assets
directory unchanged. Check the loader first, without the browser:

```text
SetEnv LINUXSO_DEBUG 1
LinuxSO WidevineCdm/_platform_specific/linux_arm64/libwidevinecdm.so "GetCdmVersion void:InitializeCdmModule_4 void:DeinitializeCdmModule"
```

## Check the resident Chromium preview

The [preview launcher](NATIVE-LINK.md#interactive-preview) sets the CEF
resource root to `BROWSE:CEF`. Its user-supplied files go in these locations.

```text
BROWSE:CEF/WidevineCdm/manifest.json
BROWSE:CEF/WidevineCdm/_platform_specific/linux_arm64/libwidevinecdm.so
```

With a working TCP stack and loopback interface, run the following commands
from the AROS Shell. Repeat after restarting the resident host whenever
the installation changes.

```text
Run >NIL: <NIL: BROWSE:ServeMedia
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

ServeMedia responds once on guest loopback and exits. Run it again for
each refresh. The embedded page calls the browser's media APIs locally.
No account, license request or external media is involved.

Check that the page reports a secure context and finishes with
`Probe = done`. The MSE entries give the result of `isTypeSupported`
for each container and codec. The EME rows request a key system and try
to create MediaKeys. A failure at `access` means the browser rejected the
configuration. A failure at `createMediaKeys` means it accepted the
configuration but could not initialize the keys. Record the results for both Clear Key and Widevine.
A rejected configuration can also indicate a missing decoder. Compare
against the MSE rows before attributing a failure to the CDM. Creating
MediaKeys alone cannot establish that a streaming title plays.

## Check combined audio and video

Use the [media profile](README.md#optional-avc-and-aac-build) with the
user-installed ARM64 CDM. Run this one-shot server after the previous
server has exited. Both use guest loopback port 19858.

```text
Run >NIL: <NIL: BROWSE:ServeCenc
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

The check requests CENC with AVC baseline and AAC-LC together. It attaches
MediaKeys to a video element, creates a temporary MediaKeySession and
detaches the keys. Look for all four results and the final completion
marker. It does not generate a license request, play a protected sample
or access a streaming account.

The December 21 AROS AArch64 QEMU run used two virtual CPUs, 4 GiB,
software rendering and the unmodified Linux ARM64 package described above.
The media page created Widevine MediaKeys for VP8, VP9 profile 0 and AVC.
AV1 was unavailable. The combined check also passed. Separately, a muted
four-second AVC/AAC clip played through MSE at 480 × 270 with 96 frames
and zero reported drops.

## Play the encrypted test stream

Start this check only when the guest has network access and a correct
clock. It fetches the 60-second [Angel One Widevine demo](https://storage.googleapis.com/shaka-demo-assets/angel-one-widevine/dash.mpd)
and sends a temporary EME license request to the Widevine test proxy
listed in the [Shaka Player demo catalog](https://github.com/shaka-project/shaka-player/blob/main/demo/common/assets.js).
It requires no streaming account. The preview contains the test page.
The media, CDM and license stay outside the package.

Wait until the desktop is ready. In QEMU, opening Chromium over Wanderer
during the desktop check can stop the VM before playback finishes. Start
the one-shot server on the same loopback port as the other checks.

```text
Run >NIL: <NIL: BROWSE:ServeWidevine
Execute BROWSE:StartChromium http://127.0.0.1:19858/
```

Look for `PASS` in the page header or `STREAM PASS` on the console. The
page loads fixed AVC and AAC representations through MSE with muted audio.
The check requires a successful license update, usable keys, a video frame
reported by the compositor at or beyond 30 seconds with usable keys, and
the end of playback at 59 seconds or later. Check two guest screenshots
during playback to confirm that the window itself is updating. A profile
error dialog can obscure the picture even while playback continues.

On December 21 the same VM configuration played the full 60 seconds at
480 x 360. The player waited for a key at 8 seconds, resumed after the
license update and reported 1,500 frames with 3 dropped. Two screenshots
15 seconds apart confirmed that the image changed. This check covers
only that test stream. Audio output, subscription playback and the
physical M1 still need separate tests. The RAM profile logged cache and
LevelDB errors. Treat it as disposable.

## Older module from Raspberry Pi OS

The 2023 module was used for the first tests in QEMU. Prefer the current one.

The [Raspberry Pi OS archive](https://archive.raspberrypi.com/debian/pool/main/w/widevine/)
lists an arm64 package. On Raspberry Pi OS 64-bit, check availability with
`apt-cache policy libwidevinecdm0:arm64`. To inspect a package without
installing it, use an empty directory on that machine.

```sh
apt download libwidevinecdm0:arm64
dpkg-deb -x ./libwidevinecdm0_*_arm64.deb unpacked
find unpacked -name manifest.json -o -name libwidevinecdm.so
```

For version 4.10.2662.3+1 the source files in that package are
`opt/WidevineCdm/manifest.json` and
`opt/WidevineCdm/gmp-widevinecdm/latest/libwidevinecdm.so`.
Check that `file` reports a 64-bit little-endian AArch64 ELF shared object.
Use the original manifest from the same package. Its module version 4,
interface 10 and host 10 match the pinned Chromium headers in
`media/cdm/api/content_decryption_module.h` and
`media/cdm/supported_cdm_versions.h`. The ARM64 manifest parser also accepts
the legacy `vp9.0` spelling for VP9 profile 0. Keep the vendor manifest
unchanged. An explicit `vp09` entry retains its normal profile set.

## Extract the same package on macOS

Run this in a fresh directory on the Mac. The commands check the observed
archive SHA-256, extract two regular files with macOS tar and leave a folder
ready to copy. No package scripts run. The hash identifies the inspected
2023 package. It does not establish current service support.

```sh
(
  set -eu
  pkg=libwidevinecdm0_4.10.2662.3+1_arm64.deb
  curl -fSL "https://archive.raspberrypi.com/debian/pool/main/w/widevine/$pkg" -o "$pkg"
  echo "0e87823a228246f4f1c7c90ac48c5f888d0607d028ac0ffd17fe610d548f5bb3  $pkg" | shasum -a 256 -c -
  dir=WidevineCdm/_platform_specific/linux_arm64
  mkdir WidevineCdm
  mkdir -p "$dir"
  tar -xOf "$pkg" 'data.tar.*' | tar -xOf - ./opt/WidevineCdm/manifest.json >WidevineCdm/manifest.json
  tar -xOf "$pkg" 'data.tar.*' | tar -xOf - ./opt/WidevineCdm/gmp-widevinecdm/latest/libwidevinecdm.so >"$dir/libwidevinecdm.so"
  file "$dir/libwidevinecdm.so"
  cat WidevineCdm/manifest.json
)
```
