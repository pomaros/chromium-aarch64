// SPDX-License-Identifier: MIT
// Copyright (c) 2026 John Knipper
// Run against a fresh single-process CEFHost in a disposable profile root.
#include <string.h>
#include <libraries/cef_host.h>
#include <proto/cef.h>
#include <proto/debug.h>
#include <proto/dos.h>
#include <proto/exec.h>

struct Library *CEFBase;
static struct CEFHostRequest r;
static struct Task *owner;
static IPTR live[2];

static int expect(ULONG command, LONG expected, ULONG active)
{
    r.command = command;
    if (CEFHostPostRequest(&r) != CEF_HOST_OK) return 0;
    WaitPort(r.message.mn_ReplyPort);
    if (GetMsg(r.message.mn_ReplyPort) != &r.message) return 0;
    if (!owner) owner = r.engine_owner;
    return owner && owner == r.engine_owner && r.result == expected &&
           r.active_sessions == active;
}

static int open_profile(const char *app, const char *profile, LONG result, ULONG count)
{
    strcpy(r.application, app);
    strcpy(r.profile, profile);
    r.session = 0;
    if (!expect(CEF_HOST_OPEN, result, count)) {
        /* A host without the guard may have granted an unexpected OPEN. */
        if (r.result == CEF_HOST_OK && r.session)
            expect(CEF_HOST_CLOSE, CEF_HOST_OK, r.active_sessions - 1);
        return 0;
    }
    if (result != CEF_HOST_OK) return !r.context && !r.ui_runner && !r.session;
    if (!r.context || !r.ui_runner || !r.session || count < 1 || count > 2) return 0;
    live[count - 1] = r.session;
    return 1;
}

static int close_last(ULONG count)
{
    r.session = live[count - 1];
    if (!expect(CEF_HOST_CLOSE, CEF_HOST_OK, count - 1)) return 0;
    live[count - 1] = 0;
    return 1;
}

#define CHECK(test) do { if (!(test)) { failed = __LINE__; goto done; } } while (0)

int main(int argc, char **argv)
{
    int failed = 0;
    int memory = argc == 2 && !strcmp(argv[1], "memory");
    int window = argc == 2 && !strcmp(argv[1], "window");
    struct MsgPort *reply = CreateMsgPort();
    CHECK(reply && (argc == 1 || memory || window));
    CEFBase = OpenLibrary((CONST_STRPTR)"cef.library", 3);
    CHECK(CEFBase);
    r.message.mn_Length = sizeof(r);
    r.message.mn_ReplyPort = reply;
    r.protocol = CEF_HOST_PROTOCOL;
    if (window) {
        CHECK(expect(CEF_HOST_STATS, CEF_HOST_OK, 1));
        CHECK(open_profile("Chromium", "Other", CEF_HOST_DENIED, 1));
        CHECK(expect(CEF_HOST_STATS, CEF_HOST_OK, 1));
        goto done;
    }
    CHECK(expect(CEF_HOST_STATS, CEF_HOST_OK, 0));
    CHECK(open_profile("BadApp", "bad/name", CEF_HOST_INVALID, 0));
    if (memory) {
        CHECK(open_profile("Chromium", "", CEF_HOST_OK, 1));
        CHECK(open_profile("Chromium", "", CEF_HOST_DENIED, 1));
        CHECK(close_last(1));
        CHECK(open_profile("Chromium", "", CEF_HOST_DENIED, 0));
        CHECK(open_profile("Chromium", "default", CEF_HOST_DENIED, 0));
    } else {
        CHECK(open_profile("Chromium", "default", CEF_HOST_OK, 1));
        CHECK(open_profile("Chromium", "Default", CEF_HOST_DENIED, 1));
        CHECK(open_profile("chromium", "default", CEF_HOST_DENIED, 1));
        CHECK(open_profile("Chromium", "", CEF_HOST_DENIED, 1));
        CHECK(open_profile("Chromium", "default", CEF_HOST_OK, 2));
        CHECK(live[0] != live[1]);
        CHECK(close_last(2));
        CHECK(close_last(1));
        CHECK(open_profile("Chromium", "Other", CEF_HOST_DENIED, 0));
        CHECK(open_profile("Chromium", "default", CEF_HOST_OK, 1));
        CHECK(close_last(1));
    }
    CHECK(expect(CEF_HOST_STATS, CEF_HOST_OK, 0));
done:
    if (live[1]) close_last(2);
    if (live[0]) close_last(1);
    KPrintF((CONST_STRPTR)"[PROFILE-GUARD] %s %s line=%ld active=%lu owner=%p\n",
            window ? "window" : memory ? "memory" : "named", failed ? "FAIL" : "PASS",
            (LONG)failed, r.active_sessions, owner);
    if (CEFBase) CloseLibrary(CEFBase);
    if (reply) DeleteMsgPort(reply);
    return failed ? RETURN_FAIL : RETURN_OK;
}
