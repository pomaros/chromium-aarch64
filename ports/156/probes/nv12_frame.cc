// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "nv12_frame.h"

#include <limits>

namespace aros_video {

scoped_refptr<media::VideoFrame> CopyNv12Frame(
    const Nv12View& source, const gfx::Rect& visible, const gfx::Size& natural,
    const gfx::ColorSpace& color, base::TimeDelta timestamp) {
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
  // CopyTo writes only the coded pixels. VideoFrame exposes the entire
  // plane span, including alignment padding. Keep those bytes defined
  // until the upload and readback paths have been measured on the target.
  auto frame = Frame::CreateZeroInitializedFrame(media::PIXEL_FORMAT_NV12,
                                                  coded, visible, natural,
                                                  timestamp);
  if (!frame || frame->stride(Frame::kY) <= 0 || frame->stride(Frame::kUV) <= 0 ||
      !source.CopyTo(frame->writable_span(Frame::kY), frame->stride(Frame::kY),
                     frame->writable_span(Frame::kUV), frame->stride(Frame::kUV))) {
    return nullptr;
  }
  frame->set_color_space(color);
  return frame;
}

}  // namespace aros_video
