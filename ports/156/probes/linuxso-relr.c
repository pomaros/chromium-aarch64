/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 * Cover an explicit RELR word, consecutive bitmaps and lifecycle hooks.
 */
static int value = 73;
static int *volatile pointers[160] = { [0 ... 159] = &value };
static int ready;
static int *result;

__attribute__((constructor)) static void start(void)
{
    ready = 1;
    for (int i = 0; i < 160; ++i)
        if (pointers[i] != &value)
            ready = 0;
}

int probe_run(void) { return ready ? 0 : 1; }
void probe_finalize_to(int *out) { result = out; }

__attribute__((destructor)) static void stop(void)
{
    if (result) *result = 91;
}
