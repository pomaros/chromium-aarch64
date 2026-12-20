// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "src/base/platform/platform.h"
#include <atomic>
#include <cstdio>

using v8::base::Thread;

class Worker final : public Thread {
 public:
  explicit Worker(LocalStorageKey key)
      : Thread(Options("V8Thread156", 1024 * 1024)), key_(key) {}

  void Run() override {
    if (GetThreadLocal(key_)) return;
    SetThreadLocal(key_, this);
    ok_.store(GetThreadLocal(key_) == this);
    SetThreadLocal(key_, nullptr);
  }

  bool passed() const { return ok_.load(); }

 private:
  LocalStorageKey key_;
  std::atomic<bool> ok_{false};
};

int main() {
  auto key = Thread::CreateThreadLocalKey();
  int ok = 0;
  Thread::SetThreadLocal(key, &ok);
  for (int i = 0; i < 8; ++i) {
    Worker worker(key);
    if (!worker.StartSynchronously()) return 1;
    worker.Join();
    if (worker.passed() && Thread::GetThreadLocal(key) == &ok) ++ok;
  }
  Thread::SetThreadLocal(key, nullptr);
  Thread::DeleteThreadLocalKey(key);
  std::printf("V8 Thread and TLS %d/8\n", ok);
  return ok == 8 ? 0 : 2;
}
