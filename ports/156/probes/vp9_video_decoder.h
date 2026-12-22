// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#ifndef AROS_PROBES_VP9_VIDEO_DECODER_H_
#define AROS_PROBES_VP9_VIDEO_DECODER_H_

#include <memory>

#include "base/task/sequenced_task_runner.h"
#include "media/base/video_decoder.h"

namespace aros_video {

// Probe for synchronous, one-visible-frame-per-packet backends. Only a
// backend that has independently verified the stream may accept Open().
class Vp9VideoDecoder final : public media::VideoDecoder {
 public:
  class Backend {
   public:
    virtual ~Backend() = default;
    virtual bool Open(const media::VideoDecoderConfig&) = 0;
    virtual scoped_refptr<media::VideoFrame> Decode(
        scoped_refptr<media::DecoderBuffer>) = 0;
    virtual bool Flush() = 0;
    // Drop references, retaining the accepted configuration for a new key.
    virtual void Reset() = 0;
  };

  Vp9VideoDecoder(std::unique_ptr<Backend> backend,
                  scoped_refptr<base::SequencedTaskRunner> runner,
                  bool platform_decoder = false);
  ~Vp9VideoDecoder() override;
  bool IsPlatformDecoder() const override;
  media::VideoDecoderType GetDecoderType() const override;
  void Initialize(const media::VideoDecoderConfig&, bool, media::CdmContext*,
                  InitCB, const OutputCB&, const media::WaitingCB&) override;
  void Decode(scoped_refptr<media::DecoderBuffer>, DecodeCB) override;
  void Reset(base::OnceClosure) override;

 private:
  enum class State { kClosed, kNeedKey, kRunning, kError, kFlushed };
  std::unique_ptr<Backend> backend_;
  scoped_refptr<base::SequencedTaskRunner> runner_;
  const bool platform_decoder_;
  State state_ = State::kClosed;
  gfx::Size size_;
  OutputCB output_;
};
}  // namespace aros_video
#endif
