// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#ifndef AROS_PROBES_NV12_FRAME_H_
#define AROS_PROBES_NV12_FRAME_H_

#include "media/base/video_frame.h"
#include "nv12_copy.h"

namespace aros_video {

// Call after CPU synchronization and before returning the decoder surface.
// The result owns its storage and can outlive that surface.
scoped_refptr<media::VideoFrame> CopyNv12Frame(
    const Nv12View& source, const gfx::Rect& visible, const gfx::Size& natural,
    const gfx::ColorSpace& color, base::TimeDelta timestamp);

}  // namespace aros_video
#endif
