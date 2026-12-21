/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 * Exercise Linux ARM64 imports without a guest libc or a vendor module.
 */
#include <stdint.h>
#include <stdarg.h>
#include <stddef.h>

struct phdr_info {
    uintptr_t base;
    const char *name;
    const void *headers;
    uint16_t count;
};

extern const uint16_t **__ctype_b_loc(void);
extern void *__libc_calloc(size_t, size_t);
extern void *__libc_malloc(size_t);
extern void *__libc_memalign(size_t, size_t);
extern void *__libc_realloc(void *, size_t);
extern void __libc_free(void *);
extern void *__memset_chk(void *, int, size_t, size_t);
extern int __open64_2(const char *, int);
extern int close(int);
extern int fcntl64(int, int, ...);
extern int __vasprintf_chk(char **, int, const char *, va_list);
extern int __vfprintf_chk(void *, int, const char *, va_list);
extern char *__fgets_chk(char *, size_t, int, void *);
extern void *fopen64(const char *, const char *);
extern int fclose(void *);
extern void *stdout;
extern int strncmp(const char *, const char *, size_t);
extern size_t mbrlen(const char *, size_t, void *);
extern int dl_iterate_phdr(int (*)(struct phdr_info *, size_t, void *), void *);
extern int _setjmp(void *) __attribute__((returns_twice));
extern void __longjmp_chk(void *, int) __attribute__((noreturn));

static int visit(struct phdr_info *info, size_t size, void *data)
{
    if (size < sizeof(*info) || !info->headers || !info->count || !info->name)
        return -1;
    return *(int *)data;
}

static int format(char **out, const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    int n = __vasprintf_chk(out, 1, fmt, args);
    va_end(args);
    va_start(args, fmt);
    int written = __vfprintf_chk(stdout, 1, fmt, args);
    va_end(args);
    return n == written ? n : -1;
}

int probe_run(void)
{
    int token = 37;
    if (dl_iterate_phdr(visit, &token) != token)
        return 1;
    const uint16_t *table = *__ctype_b_loc();
    if (!(table['A'] & 0x0400) || !(table['3'] & 0x0800) || table[-1])
        return 2;
    if (mbrlen("x", 1, NULL) != 1)
        return 3;
    char *p = __libc_malloc(16);
    if (!p || __memset_chk(p, 42, 16, 16) != p) return 4;
    p = __libc_realloc(p, 32);
    if (!p || p[15] != 42) return 5;
    __libc_free(p);
    p = __libc_calloc(16, 2);
    if (!p || p[31]) return 6;
    __libc_free(p);
    p = __libc_memalign(64, 13);
    if (!p || ((uintptr_t)p & 63)) return 7;
    __libc_free(p);

    char *text = NULL;
    if (format(&text, "LinuxSO %d\n", token) != 11 ||
        !text || strncmp(text, "LinuxSO 37\n", 12)) return 8;
    __libc_free(text);
    int fd = __open64_2("/proc/self/cmdline", 0);
    if (fd < 0 || fcntl64(fd, 3) < 0 || close(fd)) return 9;
    void *file = fopen64("/proc/self/cmdline", "r");
    char line[64];
    if (!file || !__fgets_chk(line, sizeof(line), sizeof(line), file) ||
        !line[0] || fclose(file)) return 10;

    _Alignas(16) unsigned char jump[512];
    int result = _setjmp(jump);
    if (!result) __longjmp_chk(jump, token);
    return result == token ? 0 : 11;
}
