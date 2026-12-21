// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include <proto/dos.h>
#include <stdio.h>
int main(int argc, char **argv) {
  if (argc != 2)
    return 10;
  BPTR loaded = LoadSeg((CONST_STRPTR)argv[1]);
  if (!loaded) {
    long code = IoErr();
    printf("LoadSeg %s FAIL %ld\n", argv[1], code);
    return 20;
  }
  UnLoadSeg(loaded);
  printf("LoadSeg %s PASS\n", argv[1]);
  return 0;
}
