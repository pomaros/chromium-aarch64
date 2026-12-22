// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
// AROS libc++ ABI regression probe for the initial state of libc++ locks.
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <new>
#include <type_traits>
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

template <class Mutex> static unsigned check(const char *name) {
    alignas(Mutex) unsigned char storage[sizeof(Mutex)];
    unsigned stale = 0;
    for (unsigned pattern = 0; pattern <= 255; ++pattern) {
        fill(storage, sizeof(storage), pattern);
        auto *m = ::new (storage) Mutex;
        unsigned state;
        // libc++ 20 on AROS keeps the pthread mutex at offset zero.
        std::memcpy(&state, storage + offsetof(pthread_mutex_t, initialized), sizeof(state));
        if (state != 0) {
            if (++stale <= 2 || pattern == 8 || pattern == 255)
                std::printf("%s fill=%u state=0x%x\n", name, pattern, state);
            // Do not call lock or destroy on an invalid native mutex.
            // Reusing the storage ends this unacquired object's lifetime.
            continue;
        }
        m->lock();
        m->unlock();
        if constexpr (std::is_same_v<Mutex, std::shared_mutex>) {
            m->lock_shared();
            m->unlock_shared();
        } else {
            if constexpr (std::is_same_v<Mutex, std::recursive_timed_mutex>) {
                m->lock();
                m->lock();
                m->unlock();
                m->unlock();
            }
        }
        m->~Mutex();
    }
    std::printf("%s patterns=256 stale=%u %s\n", name, stale,
                stale ? "FAIL" : "PASS");
    return stale;
}

int main() {
    unsigned failures = check<std::shared_mutex>("SharedMutex");
    failures += check<std::timed_mutex>("TimedMutex");
    failures += check<std::recursive_timed_mutex>("RecursiveTimedMutex");
    return failures ? 20 : 0;
}
