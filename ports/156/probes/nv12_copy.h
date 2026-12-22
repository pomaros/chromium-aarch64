// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#ifndef AROS_PROBES_NV12_COPY_H_
#define AROS_PROBES_NV12_COPY_H_

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <span>

namespace aros_video {

// CPU-readable, linear NV12 with separate plane extents. UV starts at the
// decoder's published offset, which may include extra luma storage rows.
struct Nv12View {
  size_t width;
  size_t height;
  size_t y_stride;
  size_t uv_stride;
  std::span<const uint8_t> y;
  std::span<const uint8_t> uv;

  static bool Fits(size_t bytes, size_t width, size_t rows, size_t stride) {
    return width && rows && stride >= width && bytes >= width &&
           rows - 1 <= (bytes - width) / stride;
  }

  bool Valid() const {
    return !(width % 2 || height % 2) &&
           Fits(y.size(), width, height, y_stride) &&
           Fits(uv.size(), width, height / 2, uv_stride);
  }

  // Destinations must be disjoint from each other and the input. Check both
  // planes before writing either one. Ignore padding, including the last row.
  bool CopyTo(std::span<uint8_t> dst_y, size_t dst_y_stride,
              std::span<uint8_t> dst_uv, size_t dst_uv_stride) const {
    if (!Valid() || !Fits(dst_y.size(), width, height, dst_y_stride) ||
        !Fits(dst_uv.size(), width, height / 2, dst_uv_stride)) {
      return false;
    }
    const auto copy = [this](std::span<const uint8_t> src, size_t src_stride,
                             std::span<uint8_t> dst, size_t dst_stride,
                             size_t rows) {
      for (size_t i = 0; i < rows; ++i) {
        auto row = src.subspan(i * src_stride, width);
        std::copy(row.begin(), row.end(), dst.subspan(i * dst_stride, width).begin());
      }
    };
    copy(y, y_stride, dst_y, dst_y_stride, height);
    copy(uv, uv_stride, dst_uv, dst_uv_stride, height / 2);
    return true;
  }
};

}  // namespace aros_video
#endif
