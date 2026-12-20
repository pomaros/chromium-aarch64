// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include <atomic>
#include <vector>
#include <string>
#include <pthread.h>
#include <cstdio>
#ifndef __AROS__
#error AROS required
#endif
static_assert(sizeof(void*) == 8);
static_assert(std::atomic<unsigned long long>::is_always_lock_free);
static void* worker(void* p) { static_cast<std::atomic<int>*>(p)->fetch_add(1); return nullptr; }
int main() {
  pthread_t t;
  std::atomic<int> value{41};
  if (pthread_create(&t,nullptr,worker,&value) || pthread_join(t,nullptr)) return 1;
  std::vector<std::string> values{"ABI", "ARM64"};
  std::printf("%s %s %d\n",values[0].c_str(),values[1].c_str(),value.load());
  return value!=42;
}
