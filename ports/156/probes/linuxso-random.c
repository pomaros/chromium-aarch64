/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 */
#include <stddef.h>

extern int __open64_2(const char *, int);
extern long read(int, void *, size_t);
extern int close(int);
extern int fcntl64(int, int, ...);
extern int fstat64(int, void *);

int probe_run(void)
{
    unsigned char buffer[513];
    unsigned long info[16];
    int fd = __open64_2("/dev/urandom", 02000000);
    if (fd < 0 || fcntl64(fd, 1) != 1 || fstat64(fd, info)) return 1;
    int copy = fcntl64(fd, 0, 0);
    if (copy < 0 || copy == fd || fcntl64(copy, 1) != 0) return 2;
    if (fcntl64(fd, 4, 04000) || fcntl64(copy, 3) != 04000) return 3;
    if (read(fd, buffer, sizeof(buffer)) != sizeof(buffer) || close(fd)) return 4;
    if (read(fd, buffer, 1) != -1) return 5;
    if (read(copy, buffer, sizeof(buffer)) != sizeof(buffer) || close(copy)) return 6;
    return 0;
}
