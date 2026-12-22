// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "nv12_frame.h"

#include <algorithm>
#include <limits>

namespace aros_video {

namespace {

// Recycled frames may have been modified by a previous consumer. CopyTo
// replaces coded pixels. Clear any bytes it leaves exposed by the span.
void ClearPadding(std::span<uint8_t> data, size_t width, size_t rows,
                  size_t stride) {
  // CopyTo already checked the last coded row fits.
  if (stride != width) {
    for (size_t y = 0; y + 1 < rows; ++y) {
      auto padding = data.subspan(y * stride + width, stride - width);
      std::fill(padding.begin(), padding.end(), 0);
    }
  }
  auto tail = data.subspan((rows - 1) * stride + width);
  std::fill(tail.begin(), tail.end(), 0);
}

scoped_refptr<media::VideoFrame> CopyFrame(
    const Nv12View& source, const gfx::Rect& visible, const gfx::Size& natural,
    const gfx::ColorSpace& color, base::TimeDelta timestamp,
    media::VideoFramePool* pool) {
  using Frame = media::VideoFrame;
  if (!source.Valid() || source.width > std::numeric_limits<int>::max() ||
      source.height > std::numeric_limits<int>::max() || visible.IsEmpty() ||
      natural.IsEmpty() || visible.x() % 2 || visible.y() % 2) {
    return nullptr;
  }
  const gfx::Size coded(static_cast<int>(source.width),
                        static_cast<int>(source.height));
  if (!gfx::Rect(coded).Contains(visible)) {
    return nullptr;
  }
  auto frame = pool ? pool->CreateFrame(media::PIXEL_FORMAT_NV12, coded,
                                        visible, natural, timestamp)
                    : Frame::CreateZeroInitializedFrame(media::PIXEL_FORMAT_NV12,
                                                        coded, visible, natural,
                                                        timestamp);
  if (!frame || frame->stride(Frame::kY) <= 0 || frame->stride(Frame::kUV) <= 0 ||
      !source.CopyTo(frame->writable_span(Frame::kY), frame->stride(Frame::kY),
                     frame->writable_span(Frame::kUV), frame->stride(Frame::kUV))) {
    return nullptr;
  }
  if (pool) {
    ClearPadding(frame->writable_span(Frame::kY), source.width, source.height,
                 frame->stride(Frame::kY));
    ClearPadding(frame->writable_span(Frame::kUV), source.width, source.height / 2,
                 frame->stride(Frame::kUV));
  }
  frame->set_color_space(color);
  return frame;
}

}  // namespace

scoped_refptr<media::VideoFrame> CopyNv12Frame(
    const Nv12View& source, const gfx::Rect& visible, const gfx::Size& natural,
    const gfx::ColorSpace& color, base::TimeDelta timestamp) {
  return CopyFrame(source, visible, natural, color, timestamp, nullptr);
}

scoped_refptr<media::VideoFrame> CopyNv12Frame(
    const Nv12View& source, const gfx::Rect& visible, const gfx::Size& natural,
    const gfx::ColorSpace& color, base::TimeDelta timestamp,
    media::VideoFramePool& pool) {
  return CopyFrame(source, visible, natural, color, timestamp, &pool);
}

}  // namespace aros_video
