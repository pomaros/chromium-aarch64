/* SPDX-License-Identifier: MIT */
/* Copyright (c) 2026 John Knipper */
#include <unistd.h>
#include <pthread.h>
#include <stdint.h>
static _Thread_local int counter = 7;
static void *worker(void *data)
{
    if (counter != 7 || getpid() != (pid_t)(intptr_t)data) return (void *)1;
    counter++;
    return NULL;
}
int main(void)
{
    pthread_t thread;
    void *result;
    int pid = getpid();
    counter = 31;
    if (pid <= 0 || pthread_create(&thread, NULL, worker, (void *)(intptr_t)pid) ||
        pthread_join(thread, &result) || result || counter != 31) return 1;
    return write(1, "LINUXHOST PASS\n", 15) == 15 ? 0 : 1;
}
