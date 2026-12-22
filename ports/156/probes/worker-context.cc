// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "aros_native_task.h"
#include "aros-native-task.h"

#include <atomic>
#include <cstdio>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
struct Probe {
  const char* path;
  int fd;
  struct stat expected;
  char first;
  std::atomic<unsigned> passed{0};
};

void CheckFile(void* arg) {
  auto& probe = *static_cast<Probe*>(arg);
  unsigned passed = 0;
  struct stat info{};
  if (fstat(probe.fd, &info) == 0 && info.st_size == probe.expected.st_size)
    passed |= 1;
  if (stat(probe.path, &info) == 0 && info.st_size == probe.expected.st_size)
    passed |= 2;
  int fd = open(probe.path, O_RDONLY);
  if (fd >= 0) {
    char first = 0;
    bool ok = read(fd, &first, 1) == 1 && first == probe.first;
    if (close(fd) == 0 && ok)
      passed |= 4;
  }
  probe.passed.store(passed);
}
}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    std::puts("Usage: WorkerContext NONEMPTY_FILE");
    return 1;
  }
  Probe probe{argv[1], open(argv[1], O_RDONLY), {}, 0};
  if (probe.fd < 0 || fstat(probe.fd, &probe.expected) ||
      read(probe.fd, &probe.first, 1) != 1) {
    std::puts("WorkerContext parent could not read fixture");
    if (probe.fd >= 0) close(probe.fd);
    return 1;
  }
  for (int round = 0; round < 8; ++round) {
    probe.passed.store(0);
    auto* browser = ArosPlatformTaskStart(CheckFile, &probe, 1024 * 1024,
                                          "Chromium context", 0);
    if (browser) ArosPlatformTaskJoin(browser);
    unsigned chrome = probe.passed.load();
    probe.passed.store(0);
    auto* engine = ArosNativeTaskStart(CheckFile, &probe, 1024 * 1024,
                                       "V8 context", 0);
    if (engine) ArosNativeTaskJoin(engine);
    unsigned v8 = probe.passed.load();
    probe.passed.store(0);
    CheckFile(&probe);
    unsigned parent = probe.passed.load();
    if (chrome != 7 || v8 != 7 || parent != 7) {
      std::printf("WorkerContext round=%d chromium=%u v8=%u parent=%u\n",
                  round, chrome, v8, parent);
      close(probe.fd);
      return 1;
    }
  }
  if (close(probe.fd) != 0) return 1;
  std::puts("WorkerContext PASS chromium=8 v8=8 parent=8");
  return 0;
}
