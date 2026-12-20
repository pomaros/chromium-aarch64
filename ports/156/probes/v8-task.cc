// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "aros-native-task.h"
#include <atomic>
#include <cstdio>
static void count(void* p){ static_cast<std::atomic<int>*>(p)->fetch_add(1); }
int main() {
  std::atomic<int> calls{0};
  for (int i=0;i<8;i++) {
    auto task=ArosNativeTaskStart(count,&calls,1024*1024,"V8Test",0);
    if (!task) return 1;
    ArosNativeTaskJoin(task);
  }
  std::printf("V8 native tasks %d/8\n",calls.load());
  return calls.load()!=8;
}
