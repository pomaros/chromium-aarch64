#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Verify I420 conversion on M1 from an isolated Chromium serial capture."""
import argparse
import hashlib
import json
from pathlib import Path
import re

PREFIX = "[CEF-BROWSER] console PLANES1 "
CODECS = ("vp09.00.10.08", "avc1.42c01e")
EXPECTED = [f"codec={c} format=I420 frames=8 deltas=7 samples=98304 pass" for c in CODECS]
PREVIEW2 = [f"codec={c} format=I420 frames=8 deltas=7 samples=32 pass" for c in CODECS]
FAULTS = ("[exec] ALERT", "[Chromium:FATAL]", ":FATAL:", "[KI] crash fault",
          "[CEF-BROWSER] load error", "[UserAlert] Program failed", "UNHANDLED EXCEPTION")


def analyze(text, require_full=False):
    rows = [s.partition(PREFIX)[2] for s in text.splitlines() if PREFIX in s]
    faults = [f for f in FAULTS if f in text]
    renderer = next((s[len("renderer="):] for s in rows if s.startswith("renderer=")), "")
    start = ["START secure=true", "renderer=" + renderer]
    full_frame = rows == [*start, *EXPECTED, "DONE"]
    ordered = full_frame or rows == [*start, *PREVIEW2, "DONE"]
    native = bool(re.fullmatch(r"ANGLE \(Mesa, Vulkan [^,]*\(Apple M1 \([^,]+, Honeykrisp-[^)]+\)",
                               renderer)) and "swiftshader" not in renderer.lower()
    return dict(passed=ordered and native and not faults and (full_frame or not require_full),
                renderer=renderer, full_frame=full_frame,
                sequence_complete=ordered, faults=faults, trace=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    parser.add_argument("--full-frame", action="store_true", help="reject Preview 2 center-only traces")
    args = parser.parse_args()
    runs, seen = [], set()
    for path in args.logs:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            parser.error(f"repeated serial capture {path}")
        seen.add(digest)
        runs.append(dict(file=path.name, sha256=digest, **analyze(data.decode("latin-1"), args.full_frame)))
    ok = sum(r["passed"] for r in runs)
    print(json.dumps(dict(attempts=len(runs), native_pass=ok, runs=runs), indent=2))
    return int(ok != len(runs))


if __name__ == "__main__":
    raise SystemExit(main())
