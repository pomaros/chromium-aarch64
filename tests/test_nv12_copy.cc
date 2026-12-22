// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "../ports/156/probes/nv12_copy.h"

#include <cassert>
#include <cstdio>
#ifdef NDEBUG
#error Run the copy checks with assertions enabled.
#endif
#ifdef __AROS__
#include <proto/dos.h>
int __nowbsupport = 1;
#else
#include <fstream>
#endif
#include <string>
#include <vector>

using aros_video::Nv12View;
using Bytes = std::vector<uint8_t>;

static Bytes ReadFixture(const std::string& path, size_t length) {
  Bytes data(length);
#ifdef __AROS__
  BPTR file = Open(path.c_str(), MODE_OLDFILE);
  if (!file) std::printf("Cannot open %s\n",path.c_str());
  assert(file);
  uint8_t extra;
  assert(Read(file,data.data(),length) == static_cast<LONG>(length));
  assert(Read(file,&extra,1) == 0);
  Close(file);
#else
  std::ifstream input(path, std::ios::binary);
  assert(input.read(reinterpret_cast<char*>(data.data()),length));
  assert(input.peek() == EOF);
#endif
  return data;
}

static void Check(Nv12View src, const Bytes& golden) {
  const size_t w = src.width, h = src.height;
  assert(golden.size() == w*h*3/2);
  const size_t ys = w+11, uvs = w+31;
  Bytes y(ys*h, 0xbc), uv(uvs*h/2, 0xbc);
  assert(src.CopyTo(y,ys,uv,uvs));
  auto check = [w](const Bytes& data, size_t stride, auto ref) {
    for (size_t i = 0; i < data.size(); ++i) {
      if (i%stride < w) assert(data[i] == *ref++);
      else assert(data[i] == 0xbc);
    }
  };
  check(y,ys,golden.begin());
  check(uv,uvs,golden.begin()+w*h);
}

int main(int argc, char** argv) {
  std::setbuf(stdout,nullptr);
  Bytes y = {1,2,3,4,0,0,5,6,7,8,0,0,9,10,11,12,0,0,13,14,15,16};
  Bytes uv = {17,18,19,20,0,21,22,23,24};
  Bytes ref(24);
  for (size_t i=0; i<ref.size(); ++i) ref[i] = i+1;
  Nv12View input{4,4,6,5,y,uv};
  Check(input,ref);
  Bytes out_y(16), out_uv(8);
  assert(!input.CopyTo(out_y,4,std::span(out_uv).first(7),4));
  assert(!input.CopyTo(std::span(out_y).first(15),4,out_uv,4));
  assert(!input.CopyTo(out_y,3,out_uv,4));
  assert(!input.CopyTo(out_y,4,out_uv,3));
  assert(!input.CopyTo(out_y,SIZE_MAX,out_uv,SIZE_MAX));
  auto reject = [&](Nv12View bad) {
    assert(!bad.CopyTo(out_y,4,out_uv,4));
    assert(out_y == Bytes(16) && out_uv == Bytes(8));
  };
  reject({4,4,6,5,input.y.first(21),uv});
  reject({4,4,6,5,y,input.uv.first(8)});
  reject({4,4,3,5,y,uv});
  reject({4,4,6,3,y,uv});
  reject({4,4,SIZE_MAX,5,y,uv});
  reject({4,4,6,SIZE_MAX,y,uv});
  reject({0,4,6,5,y,uv});
  reject({4,0,6,5,y,uv});
  reject({3,4,6,5,y,uv});
  reject({4,3,6,5,y,uv});
  reject({4,SIZE_MAX-1,6,5,y,uv});
  assert(input.CopyTo(out_y,4,out_uv,4));
  std::fill(y.begin(),y.end(),0);
  std::fill(uv.begin(),uv.end(),0);
  assert(std::equal(out_y.begin(),out_y.end(),ref.begin()));
  assert(std::equal(out_uv.begin(),out_uv.end(),ref.begin()+16));
  std::puts("NV12 copy strides, padding, bounds and source reuse PASS");
  if (argc == 1) return 0;
  assert(argc == 2);
  struct Fixture { const char* name; size_t width, height; };
  for (const Fixture& f : {Fixture{"quadrants",128,96},
                           Fixture{"126x90",126,90}, Fixture{"1024x272",1024,272}}) {
    std::string name(argv[1]);
    if (!name.ends_with(':') && !name.ends_with('/')) name += '/';
    name += f.name;
    const size_t pitch = (f.width+63)/64*64, rows = (f.height+15)/16*16;
    Bytes data = ReadFixture(name+".padded",rows*pitch*3/2);
    Bytes golden = ReadFixture(name+".nv12",f.width*f.height*3/2);
    Check({f.width,f.height,pitch,pitch,std::span(data).first(rows*pitch),
           std::span(data).subspan(rows*pitch)},golden);
    std::printf("NV12 %s samples=%zu PASS\n",f.name,golden.size());
  }
}
