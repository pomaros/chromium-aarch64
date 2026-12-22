// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
// AROS libc++ ABI regression probe for the mutex inside std::shared_mutex.
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <new>
#include <pthread.h>
#include <shared_mutex>

static_assert(offsetof(pthread_mutex_t, initialized) == 132);
static_assert(sizeof(pthread_mutex_t) == 136);
static_assert(sizeof(std::mutex) == sizeof(pthread_mutex_t));

// Keep the initial contents observable even across placement construction.
[[gnu::noinline]] static void fill(volatile unsigned char *p, size_t size, unsigned pattern) {
    for (size_t i = 0; i < size; ++i)
        p[i] = static_cast<unsigned char>(pattern);
    // Reproduce the exact published-state values, including 1 and 8.
    const auto *bytes = reinterpret_cast<const unsigned char *>(&pattern);
    for (size_t i = 0; i < sizeof(pattern); ++i)
        p[offsetof(pthread_mutex_t, initialized) + i] = bytes[i];
}

int main() {
    alignas(std::shared_mutex) unsigned char storage[sizeof(std::shared_mutex)];
    unsigned failures = 0;
    for (unsigned pattern = 0; pattern <= 255; ++pattern) {
        fill(storage, sizeof(storage), pattern);
        auto *m = ::new (storage) std::shared_mutex;
        unsigned state;
        // libc++ 20 on AROS keeps the pthread mutex at offset zero.
        std::memcpy(&state, storage + offsetof(pthread_mutex_t, initialized), sizeof(state));
        if (state != 0) {
            if (++failures <= 2 || pattern == 8 || pattern == 255)
                std::printf("SharedMutex fill=%u state=0x%x\n", pattern, state);
            // Do not call lock or destroy on an invalid native mutex.
            // Reusing the storage ends this unacquired object's lifetime.
            continue;
        }
        m->lock();
        m->unlock();
        m->lock_shared();
        m->unlock_shared();
        m->~shared_mutex();
    }
    std::printf("SharedMutex patterns=256 stale=%u %s\n", failures,
                failures ? "FAIL" : "PASS");
    return failures ? 20 : 0;
}
