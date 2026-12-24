/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 *
 * InstallWidevine DIR/A,CHECK/S -- fetch Google's Widevine module for Linux ARM64
 * and put it in DIR/WidevineCdm, where DIR is the directory with resources.pak.
 *
 * The module may not be redistributed, so every user takes it from Google: the
 * same component update service that Chrome asks names the current version, its
 * address and its SHA-256. C:curl does the transfers. The package is a CRX3
 * file: a header, then a ZIP archive whose members are stored uncompressed.
 * CHECK only prints the version on offer.
 */
#include <proto/exec.h>
#include <proto/dos.h>
#include <dos/dostags.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define APPID "oimompecagnajdejgnnjijobebaeigek"
#define SERVICE "https://update.googleapis.com/service/update2/json"
#define CHROME "159.0.8154.112"
#define SO "_platform_specific/linux_arm64/libwidevinecdm.so"
#define LIMIT (128u << 20)

static const char request[] =
    "{\"request\":{\"@os\":\"linux\",\"@updater\":\"chrome\",\"acceptformat\":\"crx3\","
    "\"app\":[{\"appid\":\"" APPID "\",\"enabled\":true,\"installsource\":\"ondemand\","
    "\"updatecheck\":{},\"version\":\"0.0.0.0\"}],\"arch\":\"arm64\",\"nacl_arch\":\"arm64\","
    "\"os\":{\"arch\":\"aarch64\",\"platform\":\"Linux\",\"version\":\"6.6.0\"},"
    "\"prodchannel\":\"stable\",\"prodversion\":\"" CHROME "\",\"protocol\":\"3.1\","
    "\"updaterchannel\":\"stable\",\"updaterversion\":\"" CHROME "\"}}";

static char ask[64], answer[64], package[64];

/* ---- SHA-256 (FIPS 180-4) ---- */
static const uint32_t K[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2 };
#define ROR(x, n) ((x) >> (n) | (x) << (32 - (n)))

static void block(uint32_t h[8], const uint8_t *p)
{
    uint32_t w[64], v[8];
    int i;
    for (i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | p[4 * i + 1] << 16 | p[4 * i + 2] << 8 | p[4 * i + 3];
    for (; i < 64; i++)
        w[i] = w[i - 16] + w[i - 7] + (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ w[i - 15] >> 3)
             + (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ w[i - 2] >> 10);
    memcpy(v, h, sizeof(v));
    for (i = 0; i < 64; i++) {
        uint32_t a = v[7] + (ROR(v[4], 6) ^ ROR(v[4], 11) ^ ROR(v[4], 25))
                   + ((v[4] & v[5]) ^ (~v[4] & v[6])) + K[i] + w[i];
        uint32_t b = (ROR(v[0], 2) ^ ROR(v[0], 13) ^ ROR(v[0], 22))
                   + ((v[0] & v[1]) ^ (v[0] & v[2]) ^ (v[1] & v[2]));
        memmove(v + 1, v, 7 * sizeof(*v));
        v[4] += a;
        v[0] = a + b;
    }
    for (i = 0; i < 8; i++)
        h[i] += v[i];
}

static void sha256(const uint8_t *p, size_t n, char hex[65])
{
    uint32_t h[8] = { 0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19 };
    uint8_t tail[128] = { 0 };
    size_t left = n, size;
    int i;
    for (; left >= 64; left -= 64, p += 64)
        block(h, p);
    memcpy(tail, p, left);
    tail[left] = 0x80;
    size = left < 56 ? 64 : 128;
    for (i = 0; i < 8; i++)
        tail[size - 1 - i] = (uint8_t)((uint64_t)n * 8 >> 8 * i);
    block(h, tail);
    if (size == 128)
        block(h, tail + 64);
    for (i = 0; i < 8; i++)
        sprintf(hex + 8 * i, "%08x", (unsigned)h[i]);
}

/* ---- files ---- */
static uint8_t *load(const char *name, size_t *size)
{
    FILE *f = fopen(name, "rb");
    uint8_t *p = NULL;
    long n;
    if (!f)
        return NULL;
    if (!fseek(f, 0, SEEK_END) && (n = ftell(f)) > 0 && (unsigned long)n <= LIMIT
        && !fseek(f, 0, SEEK_SET) && (p = malloc(n + 1))) {
        if (fread(p, 1, n, f) == (size_t)n) {
            p[n] = 0;
            *size = n;
        } else {
            free(p);
            p = NULL;
        }
    }
    fclose(f);
    return p;
}

static int save(const char *name, const void *data, size_t size)
{
    FILE *f = fopen(name, "wb");
    int ok = f && fwrite(data, 1, size, f) == size;
    if (f && fclose(f))
        ok = 0;
    if (!ok)
        printf("InstallWidevine: cannot write %s\n", name);
    return ok;
}

static int directory(const char *name)
{
    BPTR lock = Lock((CONST_STRPTR)name, SHARED_LOCK);
    if (!lock)
        lock = CreateDir((CONST_STRPTR)name);
    if (!lock)
        printf("InstallWidevine: cannot create %s\n", name);
    else
        UnLock(lock);
    return lock != BNULL;
}

/* ---- the answer of the update service ---- */
static int text(const char *from, const char *key, const char *allowed, char *out, size_t size)
{
    size_t n;
    if (!from || !(from = strstr(from, key)))
        return 0;
    from += strlen(key);
    n = strspn(from, allowed);
    if (!n || n >= size || from[n] != '"')
        return 0;
    memcpy(out, from, n);
    out[n] = 0;
    return 1;
}

/* ---- the stored members of the archive ---- */
static uint32_t le(const uint8_t *p, int n)
{
    uint32_t v = 0;
    while (n--)
        v = v << 8 | p[n];
    return v;
}

static const uint8_t *member(const uint8_t *z, size_t size, const char *name, size_t *length)
{
    size_t end, at;
    unsigned count;
    if (size < 22)
        return NULL;
    for (end = size - 22; le(z + end, 4) != 0x06054b50; end--)
        if (!end || size - end > 65557)
            return NULL;
    count = le(z + end + 10, 2);
    at = le(z + end + 16, 4);
    while (count--) {
        size_t n, local, start;
        if (at > size || size - at < 46 || le(z + at, 4) != 0x02014b50)
            return NULL;
        n = le(z + at + 28, 2);
        if (size - at - 46 < n)
            return NULL;
        if (n == strlen(name) && !memcmp(z + at + 46, name, n)) {
            *length = le(z + at + 24, 4);
            local = le(z + at + 42, 4);
            if (le(z + at + 10, 2) || *length != le(z + at + 20, 4)
                || local > size || size - local < 30 || le(z + local, 4) != 0x04034b50)
                return NULL;
            start = local + 30 + le(z + local + 26, 2) + le(z + local + 28, 2);
            return start <= size && size - start >= *length ? z + start : NULL;
        }
        at += 46 + n + le(z + at + 30, 2) + le(z + at + 32, 2);
    }
    return NULL;
}

/* ---- the three steps ---- */
static int curl(const char *arguments)
{
    static char line[1200];
    if (snprintf(line, sizeof(line), "C:curl -fsSL --proto \"=https\" --connect-timeout 20 --retry 2 %s", arguments)
        >= (int)sizeof(line))
        return 0;
    return SystemTags((CONST_STRPTR)line, NP_StackSize, 1000000, TAG_DONE) == 0;
}

static int install(const char *dir, const uint8_t *z, size_t size)
{
    static const char *const names[] = { "LICENSE", SO, "manifest.json" };
    static const char *const dirs[] = { "", "/_platform_specific", "/_platform_specific/linux_arm64" };
    const uint8_t *data[3];
    size_t length[3];
    char root[512], name[640];
    int i;
    for (i = 0; i < 3; i++)
        if (!(data[i] = member(z, size, names[i], &length[i]))) {
            printf("InstallWidevine: no usable %s in the package\n", names[i]);
            return 0;
        }
    if (length[1] < 20 || memcmp(data[1], "\177ELF\2\1", 6) || le(data[1] + 18, 2) != 183) {
        printf("InstallWidevine: the module is not an AArch64 ELF file\n");
        return 0;
    }
    if (strlen(dir) + 32 > sizeof(root))
        return 0;
    strcpy(root, dir);
    AddPart((STRPTR)root, (CONST_STRPTR)"WidevineCdm", sizeof(root));
    for (i = 0; i < 3; i++) {
        snprintf(name, sizeof(name), "%s%s", root, dirs[i]);
        if (!directory(name))
            return 0;
    }
    /* The browser looks for the manifest: it goes first and comes back last. */
    snprintf(name, sizeof(name), "%s/%s", root, names[2]);
    DeleteFile((CONST_STRPTR)name);
    for (i = 0; i < 3; i++) {
        snprintf(name, sizeof(name), "%s/%s", root, names[i]);
        if (!save(name, data[i], length[i]))
            return 0;
    }
    printf("Installed in %s. Restart Chromium to use it.\n", root);
    return 1;
}

int main(void)
{
    static const char lower[] = "0123456789abcdefghijklmnopqrstuvwxyz";
    static char hash[80], actual[65], base[400], file[200], version[40], line[900];
    IPTR args[2] = { 0 };
    struct RDArgs *rd = ReadArgs((CONST_STRPTR)"DIR/A,CHECK/S", args, NULL);
    ULONG id = (ULONG)(IPTR)FindTask(NULL);
    uint8_t *p = NULL;
    size_t size = 0, head;
    BPTR lock;
    int rc = RETURN_FAIL;
    if (!rd) {
        PrintFault(IoErr(), (CONST_STRPTR)"InstallWidevine");
        return RETURN_FAIL;
    }
    if (!(lock = Lock((CONST_STRPTR)args[0], SHARED_LOCK))) {
        PrintFault(IoErr(), (CONST_STRPTR)args[0]);
        FreeArgs(rd);
        return RETURN_FAIL;
    }
    UnLock(lock);
    snprintf(ask, sizeof(ask), "T:widevine-%08x.ask", (unsigned)id);
    snprintf(answer, sizeof(answer), "T:widevine-%08x.json", (unsigned)id);
    snprintf(package, sizeof(package), "T:widevine-%08x.crx", (unsigned)id);

    if (!save(ask, request, sizeof(request) - 1))
        goto out;
    snprintf(line, sizeof(line), "-m 60 -H \"Content-Type: application/json\" --data-binary @%s -o %s " SERVICE, ask, answer);
    if (!curl(line) || !(p = load(answer, &size))) {
        printf("InstallWidevine: Google's update service did not answer\n");
        goto out;
    }
    {
        const char *json = (const char *)p, *manifest = strstr(json, "\"manifest\":");
        char allowed[80];
        snprintf(allowed, sizeof(allowed), "%s._-/", lower);
        if (!text(json, "\"codebase\":\"https://www.google.com/", allowed, base, sizeof(base))
            || !text(manifest, "\"version\":\"", "0123456789.", version, sizeof(version))
            || !text(manifest, "\"hash_sha256\":\"", "0123456789abcdef", hash, sizeof(hash))
            || strlen(hash) != 64
            || !text(manifest, "\"name\":\"", allowed, file, sizeof(file))) {
            printf("InstallWidevine: the update service offers no module\n");
            goto out;
        }
    }
    printf("Widevine %s for Linux ARM64, from Google\n", version);
    if (args[1]) {
        rc = RETURN_OK;
        goto out;
    }
    free(p);
    p = NULL;
    snprintf(line, sizeof(line), "-m 900 -o %s https://www.google.com/%s%s", package, base, file);
    if (!curl(line) || !(p = load(package, &size))) {
        printf("InstallWidevine: the download failed\n");
        goto out;
    }
    sha256(p, size, actual);
    if (strcmp(actual, hash)) {
        printf("InstallWidevine: the package is damaged (SHA-256 %s)\n", actual);
        goto out;
    }
    if (size < 12 || memcmp(p, "Cr24", 4) || le(p + 4, 4) != 3 || (head = le(p + 8, 4)) > size - 12) {
        printf("InstallWidevine: the package is not a CRX3 file\n");
        goto out;
    }
    if (install((const char *)args[0], p + 12 + head, size - 12 - head))
        rc = RETURN_OK;
out:
    free(p);
    DeleteFile((CONST_STRPTR)ask);
    DeleteFile((CONST_STRPTR)answer);
    DeleteFile((CONST_STRPTR)package);
    FreeArgs(rd);
    return rc;
}
