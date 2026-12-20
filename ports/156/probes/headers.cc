// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include "include/cef_version.h"
#include "include/capi/cef_app_capi.h"
#include "v8.h"
#include <cstdio>
static_assert(CHROME_VERSION_MAJOR==156 && CHROME_VERSION_BUILD==8078);
static_assert(V8_MAJOR_VERSION==15 && V8_MINOR_VERSION==6);
static_assert(sizeof(void*)==8 && sizeof(v8::Local<v8::Value>)==8);
#if !defined(OS_AROS) || !defined(ARCH_CPU_ARM64)
#error wrong CEF platform
#endif
int main() {
  std::printf("CEF %d.%d.%d.%d V8 %d.%d API %zu\n", CHROME_VERSION_MAJOR,
      CHROME_VERSION_MINOR, CHROME_VERSION_BUILD, CHROME_VERSION_PATCH,
      V8_MAJOR_VERSION,V8_MINOR_VERSION,sizeof(cef_settings_t));
}
