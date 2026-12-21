// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "aros_native_task.h"
#include "aros-native-task.h"

// Parse the kernel scheduler enum before POSIX headers define SCHED_RR.
#include <aros/kernel.h>
#include <atomic>
#include <cstdio>
#include <exec/tasks.h>
#include <resources/task.h>
#include <proto/exec.h>
#include <proto/kernel.h>
#include <proto/task.h>

namespace {
unsigned ReadMask() {
  APTR KernelBase = OpenResource(reinterpret_cast<CONST_STRPTR>("kernel.resource"));
  APTR TaskResBase = OpenResource(reinterpret_cast<CONST_STRPTR>("task.resource"));
  if (!KernelBase || !TaskResBase)
    return 0;
  APTR mask = KrnAllocCPUMask();
  if (!mask)
    return 0;
  KrnClearCPUMask(mask);
  TagItem query[] = {{TaskTag_CPUAffinity, reinterpret_cast<IPTR>(mask)},
                     {TAG_DONE, 0}};
  QueryTaskTagList(FindTask(nullptr), query);
  unsigned bits = 0;
  for (unsigned cpu = 0; cpu < KrnGetCPUCount() && cpu < 32; ++cpu) {
    if (KrnCPUInMask(cpu, mask))
      bits |= 1u << cpu;
  }
  KrnFreeCPUMask(mask);
  return bits;
}

void CaptureMask(void* context) {
  static_cast<std::atomic<unsigned>*>(context)->store(ReadMask());
}
}  // namespace

int main() {
  APTR KernelBase = OpenResource(reinterpret_cast<CONST_STRPTR>("kernel.resource"));
  const unsigned cpus = KernelBase ? KrnGetCPUCount() : 0;
  if (cpus < 2 || cpus > 32) {
    std::puts("WorkerAffinity needs 2 to 32 online CPUs");
    return 1;
  }
  const unsigned all = ~0u >> (32 - cpus);
  const unsigned before = ReadMask();
  std::atomic<unsigned> blink{0}, v8{0};
  auto* platform = ArosPlatformTaskStart(CaptureMask, &blink, 1024 * 1024,
                                         "Chromium affinity", 0);
  if (!platform)
    return 1;
  ArosPlatformTaskJoin(platform);
  auto* native = ArosNativeTaskStart(CaptureMask, &v8, 1024 * 1024,
                                     "V8 affinity", 0);
  if (!native)
    return 1;
  ArosNativeTaskJoin(native);
  const unsigned after = ReadMask();
  std::printf("WorkerAffinity parent=%x chromium=%x v8=%x after=%x all=%x\n",
              before, blink.load(), v8.load(), after, all);
  if (!before || before != after || blink.load() != all || v8.load() != all)
    return 1;
  std::puts("WorkerAffinity PASS");
  return 0;
}
