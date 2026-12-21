// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include <proto/cef-blink.h>
#include <proto/exec.h>
#include <stdio.h>
struct Library *CEFBlinkBase;
int main(void) {
  CEFBlinkBase = OpenLibrary((CONST_STRPTR) "cef-blink.library", 3);
  if (!CEFBlinkBase) {
    puts("OpenLibrary cef-blink.library failed");
    return 20;
  }
  int major = CEFBlinkVersionInfo(0);
  printf("CEF %d Chrome %d.%d.%d.%d\n", major, (int)CEFBlinkVersionInfo(4),
         (int)CEFBlinkVersionInfo(5), (int)CEFBlinkVersionInfo(6),
         (int)CEFBlinkVersionInfo(7));
  CloseLibrary(CEFBlinkBase);
  return major == 156 ? 0 : 20;
}
