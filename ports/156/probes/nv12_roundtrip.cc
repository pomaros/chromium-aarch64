// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "nv12_frame.h"

#include <algorithm>
#include <array>
#include <cstdio>
#include <vector>

#include <proto/dos.h>

#define REQUIRE(x)                         \
  do {                                     \
    if (!(x))                              \
      return Fail(__LINE__, #x);           \
  } while (0)

namespace {
constexpr size_t kFrameBytes = 128 * 96 * 3 / 2;

int Fail(int line, const char* reason) {
  std::printf("VFRAME fail line=%d reason=%s\n", line, reason);
  return 10;
}

bool Load(const char* path, std::vector<uint8_t>& input) {
  BPTR file = Open(reinterpret_cast<CONST_STRPTR>(path), MODE_OLDFILE);
  if (!file) return false;
  uint8_t extra;
  const bool complete = Read(file, input.data(), input.size()) ==
                            static_cast<LONG>(input.size()) &&
                        Read(file, &extra, 1) == 0;
  Close(file);
  return complete;
}
}  // namespace

int main(int argc, char** argv) {
  using Frame = media::VideoFrame;
  REQUIRE(argc <= 2);
  const gfx::Size coded(128, 96);
  const gfx::Rect crop(2, 4, 126, 90);
  const gfx::Size natural(252, 180);
  const auto color = gfx::ColorSpace::CreateREC601();
  std::array<scoped_refptr<Frame>, 8> frames;
  std::vector<uint8_t> reference(kFrameBytes * frames.size());
  if (argc == 2) {
    if (!Load(argv[1], reference))
      return Fail(__LINE__, "expected a readable 147456-byte NV12 file");
  } else {
    for (size_t i = 0; i < reference.size(); ++i)
      reference[i] = (i * 13 + i / kFrameBytes) % 256;
  }
  std::vector<uint8_t> y(160 * 96, 0xab), uv(192 * 48, 0xcd);
  const aros_video::Nv12View source{128, 96, 160, 192, y, uv};
  REQUIRE(!CopyNv12Frame(source, gfx::Rect(1, 0, 126, 90), natural, color, {}));
  REQUIRE(!CopyNv12Frame(source, gfx::Rect(2, 4, 128, 96), natural, color, {}));

  // Keep eight frames alive while reusing the very same two input buffers.
  for (size_t i = 0; i < frames.size(); ++i) {
    auto begin = reference.begin() + i * kFrameBytes;
    for (size_t row = 0; row < 96; ++row)
      std::copy_n(begin + row * 128, 128, y.begin() + row * 160);
    for (size_t row = 0; row < 48; ++row)
      std::copy_n(begin + (96 + row) * 128, 128, uv.begin() + row * 192);
    frames[i] = CopyNv12Frame(source, crop, natural, color,
                               base::Microseconds(i * 1000000 / 24));
    REQUIRE(frames[i]);
  }
  std::fill(y.begin(), y.end(), 0);
  std::fill(uv.begin(), uv.end(), 0);
  for (size_t i = frames.size(); i-- > 0;) {
    auto& frame = frames[i];
    REQUIRE(frame->format() == media::PIXEL_FORMAT_NV12);
    REQUIRE(frame->coded_size() == coded && frame->visible_rect() == crop);
    REQUIRE(frame->natural_size() == natural && frame->ColorSpace() == color);
    REQUIRE(frame->timestamp() == base::Microseconds(i * 1000000 / 24));
    size_t index = i * kFrameBytes;
    for (auto plane : {Frame::kY, Frame::kUV}) {
      const auto data = frame->data_span(plane);
      const size_t stride = frame->stride(plane);
      const size_t rows = plane == Frame::kY ? 96 : 48;
      REQUIRE(stride >= 128 && data.size() >= stride * (rows - 1) + 128);
      for (size_t row = 0; row < rows; ++row)
        for (size_t x = 0; x < 128; ++x)
          REQUIRE(data[row * stride + x] == reference[index++]);
    }
    REQUIRE(index == (i + 1) * kFrameBytes);
    frame.reset();
  }
  // The second consumer dirties both planes including row padding. Keep
  // the first frame live through reuse and the third beyond pool teardown.
  scoped_refptr<Frame> survivor;
  const gfx::Size small(126, 90);
  const gfx::Rect full(small);
  const aros_video::Nv12View padded{126, 90, 160, 192, y, uv};
  {
    media::VideoFramePool pool;
    auto first = CopyNv12Frame(padded, full, small, color, {}, pool);
    auto second = CopyNv12Frame(padded, full, small, color, {}, pool);
    REQUIRE(first && second);
    const auto* address = second->data(Frame::kY);
    REQUIRE(address != first->data(Frame::kY));
    for (auto plane : {Frame::kY, Frame::kUV}) {
      auto data = second->writable_span(plane);
      std::fill(data.begin(), data.end(), 0xff);
    }
    second.reset();
    std::fill(y.begin(), y.end(), 0x45);
    std::fill(uv.begin(), uv.end(), 0x67);
    REQUIRE(!CopyNv12Frame(padded, crop, small, color, {}, pool));
    survivor = CopyNv12Frame(padded, full, small, color, base::Microseconds(7), pool);
    REQUIRE(survivor && survivor->data(Frame::kY) == address);
    for (auto plane : {Frame::kY, Frame::kUV}) {
      const auto data = first->data_span(plane);
      REQUIRE(std::all_of(data.begin(), data.end(), [](uint8_t b) { return !b; }));
    }
  }
  REQUIRE(survivor->timestamp() == base::Microseconds(7));
  REQUIRE(survivor->ColorSpace() == color);
  for (auto plane : {Frame::kY, Frame::kUV}) {
    const auto data = survivor->data_span(plane);
    const size_t stride = survivor->stride(plane);
    const size_t rows = plane == Frame::kY ? 90 : 45;
    REQUIRE(stride > 126);
    for (size_t i = 0; i < data.size(); ++i) {
      const bool pixel = i % stride < 126 && i / stride < rows;
      REQUIRE(data[i] == (pixel ? (plane == Frame::kY ? 0x45 : 0x67) : 0));
    }
  }
  std::printf("VFRAME reuse=pass padding=pass shutdown=pass\n");
  std::printf("VFRAME source=%s frames=8 nv12=147456 crop=pass color=pass timestamp=pass ownership=pass\n",
              argc == 2 ? "file" : "pattern");
  return 0;
}
