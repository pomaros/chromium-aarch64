# Attribution and licences

The AROS port of Chromium is the work of [Terminills](https://github.com/terminills/chromium-aros-patches) and its contributors, published under the AROS Public License 1.1. This repository is built on it, with thanks. Chromium, V8, ANGLE, Skia, Dawn and their dependencies retain their respective copyright notices and licences. Fetch those licences with the pinned source repositories and retain them in any binary distribution.

`ports/156/probes/clang-p2280.cpp`, `ports/156/clang-20.1.0-p2280-static-init.diff` and the patches `ozone-opaque-windows`, `mojo-clone-vector-bool`, `ffmpeg-mmal` and `media-mmal` in `ports/156` are by Bo Ståle Kopperud, from pull request 3 of terminills/chromium-aros-patches, under the AROS Public License 1.1 of that port and the licences of the projects they change.

Downstream patches are transformations of those projects. Their original source licences continue to apply to derived code. The top-level MIT licence applies to original repository tools and metadata only. No firmware or physical Apple hardware implementation is included.
