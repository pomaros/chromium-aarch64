// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "vp9_video_decoder.h"

#include "base/functional/bind.h"
#include "media/base/decoder_buffer.h"
#include "media/base/timestamp_constants.h"
#include "media/base/video_decoder_config.h"
#include "media/base/video_frame.h"

namespace aros_video {
namespace {
using Code = media::DecoderStatus::Codes;

Code CheckConfig(const media::VideoDecoderConfig& config) {
  if (config.is_encrypted())
    return Code::kUnsupportedEncryptionMode;
  if (config.codec() != media::VideoCodec::kVP9)
    return Code::kUnsupportedCodec;
  if (config.profile() != media::VP9PROFILE_PROFILE0)
    return Code::kUnsupportedProfile;
  const auto size = config.coded_size();
  if (!config.IsValidConfig() || size.width() < 64 || size.width() > 1280 ||
      size.height() < 64 || size.height() > 720 ||
      ((size.width() | size.height()) & 1) ||
      config.alpha_mode() != media::VideoDecoderConfig::AlphaMode::kIsOpaque ||
      config.visible_rect() != gfx::Rect(size) || config.natural_size() != size)
    return Code::kUnsupportedConfig;
  return Code::kOk;
}
}  // namespace

Vp9VideoDecoder::Vp9VideoDecoder(std::unique_ptr<Backend> backend,
                                 scoped_refptr<base::SequencedTaskRunner> runner,
                                 bool platform_decoder)
    : backend_(std::move(backend)), runner_(std::move(runner)),
      platform_decoder_(platform_decoder) {}

Vp9VideoDecoder::~Vp9VideoDecoder() = default;

bool Vp9VideoDecoder::IsPlatformDecoder() const {
  return platform_decoder_;
}

media::VideoDecoderType Vp9VideoDecoder::GetDecoderType() const {
  return platform_decoder_ ? media::VideoDecoderType::kUnknown
                           : media::VideoDecoderType::kTesting;
}

void Vp9VideoDecoder::Initialize(const media::VideoDecoderConfig& config,
                                 bool, media::CdmContext*, InitCB done,
                                 const OutputCB& output, const media::WaitingCB&) {
  if (state_ != State::kClosed)
    backend_->Reset();
  output_.Reset();
  state_ = State::kClosed;
  auto result = CheckConfig(config);
  if (result == Code::kOk) {
    if (!output || !backend_->Open(config)) {
      result = Code::kUnsupportedConfig;
    } else {
      state_ = State::kNeedKey;
      size_ = config.coded_size();
      output_ = output;
    }
  }
  std::move(done).Run(result);
}

void Vp9VideoDecoder::Decode(scoped_refptr<media::DecoderBuffer> buffer,
                             DecodeCB done) {
  Code result = Code::kOk;
  scoped_refptr<media::VideoFrame> frame;
  if (state_ == State::kClosed) {
    result = Code::kNotInitialized;
  } else if (state_ == State::kError || state_ == State::kFlushed) {
    result = Code::kDecoderStreamInErrorState;
  } else if (!buffer) {
    result = Code::kInvalidArgument;
  } else if (buffer->end_of_stream()) {
    // Before the first key the backend has no pending output. Seeking to
    // the end may produce EOS directly after initialization or Reset().
    if (state_ == State::kNeedKey || backend_->Flush())
      state_ = State::kFlushed;
    else
      result = Code::kPlatformDecodeFailure;
  } else if (buffer->decrypt_config()) {
    result = Code::kUnsupportedEncryptionMode;
  } else if (!buffer->size() || buffer->size() > 65535) {
    result = Code::kMalformedBitstream;
  } else if (buffer->timestamp() == media::kNoTimestamp) {
    result = Code::kMissingTimestamp;
  } else if (state_ == State::kNeedKey && !buffer->is_key_frame()) {
    result = Code::kKeyFrameRequired;
  } else {
    const auto pts = buffer->timestamp();
    frame = backend_->Decode(std::move(buffer));
    if (!frame || frame->format() != media::PIXEL_FORMAT_NV12 ||
        frame->timestamp() != pts || frame->coded_size() != size_ ||
        frame->visible_rect() != gfx::Rect(size_) || frame->natural_size() != size_)
      result = Code::kPlatformDecodeFailure;
    else
      state_ = State::kRunning;
  }
  if (result != Code::kOk && state_ != State::kClosed)
    state_ = State::kError;

  // Queue completion before calling out. A reentrant Reset must queue its
  // closure behind this completion, and the consumer may destroy us.
  runner_->PostTask(FROM_HERE, base::BindOnce(std::move(done),
                                              media::DecoderStatus(result)));
  if (result == Code::kOk && frame) {
    auto output = output_;
    output.Run(std::move(frame));
  }
}

void Vp9VideoDecoder::Reset(base::OnceClosure done) {
  if (state_ != State::kClosed) {
    backend_->Reset();
    state_ = State::kNeedKey;
  }
  runner_->PostTask(FROM_HERE, std::move(done));
}
}  // namespace aros_video
