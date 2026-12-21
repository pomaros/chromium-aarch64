/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 * Build as a freestanding Linux DSO with stack protection enabled.
 */
#include <stdint.h>

extern uintptr_t __stack_chk_guard;
extern char *program_invocation_short_name;

int probe_run(void)
{
    if (!__stack_chk_guard || (__stack_chk_guard & 0xff))
        return 1;
    const char *name = program_invocation_short_name;
    if (!name || !*name)
        return 2;
    for (; *name; ++name)
        if (*name == ':' || *name == '/')
            return 3;
    return 0;
}
