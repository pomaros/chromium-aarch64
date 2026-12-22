# CEFHost profiles on AArch64 Chromium 156

The default CEFHost uses a single process. Chromium's
RenderProcessHostImpl::IsSuitableHost assumes a single BrowserContext in
this mode. A mismatched storage partition terminates the renderer and
the host in GetProcessHostForSiteInstance. The host therefore binds the
first successful OPEN to one application and named profile for its entire
lifetime. Names are case-sensitive. Reopening the exact pair works even
after all windows close. Switching profiles requires a host restart.

A different application, a different profile or an independent in-memory
context receives CEF_HOST_DENIED before CEF creates a request context.
An empty profile denotes an independent context on every OPEN. If the
first successful request is anonymous, no subsequent OPEN can share it.
Use CEFHostProbe wait or stats to check readiness. A probe that opens an
anonymous session needs a separate test host. The explicit
--native-children path keeps the earlier admission policy. Protocol v1
and the on-disk profile layout are unchanged.

## Relaunch benchmarks

Use a fresh host and a disposable root for benchmark runs. For example,
after assigning the matching preview libraries on a test image, run

    Stack 16777216
    Run >NIL: <NIL: ChromiumPreview:CEFHost RAM:ScrollTest --resources-dir ChromiumPreview:CEF --allow-stop --software-rendering --no-session-restore
    ChromiumPreview:CEFHostProbe wait

Use the same application and explicit profile for every launch.
The optional --no-session-restore switch clears persist_session_cookies
for named contexts. CEF 156 uses this field in chrome_browser_context.cc
to select the new-tab startup preference. This also disables persistence
of session cookies. It does not erase the profile, prevent user-created
tabs or change persistent cookie expiration. Avoid this switch for a
normal user profile. The default retains the original behavior.

Check the serial trace for every launch. The interactive test should
load a different HTTP page each time, close the whole window and wait
for callbacks-drained active=0 before the next launch. Count created
and closed tab IDs between connection and callback drain. Reject a
single-tab result if another tab appeared, if a callback did not drain
or if an alert occurred. Never delete session files under a running host.

## Regression probe

Run prepare.py on a separate workspace and build the CEF support files.
Compile probes/ProfileGuard.c like CEFHostProbe.c in build-engine-support,
using the same SDK, generated headers and libcef.a. No engine relink is
required. Each command below assumes a separate disposable host.

* Run ProfileGuard on an idle host. It checks an invalid name, a named
  session, case changes, a second simultaneous session for the same
  profile, and a switch and reopen after both sessions close.
* Run ProfileGuard memory on another idle host. It checks independent
  in-memory requests during and after the first session.
* Open one Chromium window on the default profile, then run
  Chromium about:blank Other. Expect the second command to fail. Run
  ProfileGuard window with the original window still open. It verifies
  that the same owner answers before and after another rejected OPEN,
  with exactly one active session.

Require a PROFILE-GUARD PASS line for each case and no fatal error.
For the two idle tests the final count must be zero. For the live window
it must stay at one. Use the same engine, launcher and V8 across both
arms of each comparison. Test normal and benchmark startup separately.
