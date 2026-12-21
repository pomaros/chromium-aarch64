// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
#include <proto/dos.h>
#include <proto/exec.h>
#include <proto/v8.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

struct Library *V8Base;

static long long now_us(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t)) {
    perror("clock_gettime");
    exit(20);
  }
  return (long long)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static int load(const char *file) {
  long long start = now_us();
  BPTR seg = LoadSeg((CONST_STRPTR)file);
  long long loaded = now_us();
  if (!seg)
    return 0;
  UnLoadSeg(seg);
  long long done = now_us();
  printf("LOAD %s load_us=%lld unload_us=%lld\n", file, loaded - start,
         done - loaded);
  return 1;
}

int main(int argc, char **argv) {
  setvbuf(stdout, NULL, _IONBF, 0);
  if (argc != 3)
    return 10;
  for (int i = 0; i < 5; ++i)
    if (!load(argv[1]) || !load(argv[2]))
      return 20;

  int status = 20;
  long long start = now_us();
  V8Base = OpenLibrary((CONST_STRPTR)"v8.library", 0);
  long long opened = now_us();
  if (!V8Base)
    return 20;
  // Run only in a fresh guest. This flag applies to the whole V8 engine.
  typedef void (*SetFlags)(const char *, size_t);
  SetFlags set_flags = (SetFlags)V8FindEngineSymbol(
      (CONST_STRPTR)"_ZN2v82V818SetFlagsFromStringEPKcm");
  if (!set_flags)
    goto close_lib;
  set_flags("--jitless", strlen("--jitless"));
  if (!V8Initialize())
    goto close_lib;
  APTR isolate = V8CreateIsolate();
  if (!isolate)
    goto cleanup;
  APTR context = V8CreateContext(isolate);
  if (!context)
    goto destroy;
  printf("V8 jitless open_us=%lld setup_us=%lld\n", opened - start, now_us() - opened);
  const char code[] =
      "(()=>{let s=0;for(let i=0;i<1000000;++i)s+=i&255;return s;})()";
  for (int i = 0; i < 10; ++i) {
    char result[64] = {0};
    start = now_us();
    LONG rc = V8Eval(isolate, context, (CONST_STRPTR)code, (STRPTR)result,
                     sizeof(result));
    long long elapsed = now_us() - start;
    if (rc || strcmp(result, "127493856") || elapsed <= 0)
      goto finished;
    printf("JS sample=%d eval_us=%lld result=%s\n", i, elapsed, result);
  }
  status = 0;
finished:
  V8DestroyContext(isolate, context);
destroy:
  V8DestroyIsolate(isolate);
cleanup:
  V8Cleanup();
close_lib:
  CloseLibrary(V8Base);
  if (!status)
    puts("ENGINE TIMING PASS");
  return status;
}
