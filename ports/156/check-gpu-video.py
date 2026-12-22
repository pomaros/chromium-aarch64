#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Check one Chromium GPU probe per serial file, keeping incomplete launches."""

import argparse
import hashlib
import json
from pathlib import Path
import re

CODECS = ("vp09.00.10.08", "avc1.42c01e")
PREFS = ("prefer-software", "no-preference", "prefer-hardware")
PREFIX = "[CEF-BROWSER] console "


def analyze(text):
    lines = [line.partition(PREFIX)[2] for line in text.splitlines() if PREFIX in line]
    start, end = "GPU1 START secure=true", "GPU1 DONE"
    faults = any(s in text for s in ("[Chromium:FATAL]", "[exec] ALERT", ":FATAL:", "GPU1 fatal="))
    done = (not faults and lines.count(start) == lines.count(end) == 1
            and lines.index(start) < lines.index(end))
    rows = lines[lines.index(start)+1:lines.index(end)] if done else []
    gl = {}
    for kind in ("webgl", "webgl2"):
        prefix = "GPU1 " + kind + " renderer="
        names = [s[len(prefix):] for s in rows if s.startswith(prefix)]
        gl[kind] = (len(names) == 1 and names[0].startswith("ANGLE (")
                    and all(word in names[0] for word in ("Vulkan", "Apple M1", "Honeykrisp"))
                    and rows.count("GPU1 " + kind + " shader=pass") == 1
                    and not any(s.startswith("GPU1 " + kind + " failed=") for s in rows))
    video = {}
    for codec in CODECS:
        video[codec] = {}
        for pref in PREFS:
            prefix = f"VIDEO1 codec={codec} pref={pref} "
            matches = [s[len(prefix):] for s in rows if s.startswith(prefix)]
            video[codec][pref] = matches[0] if len(matches) == 1 else "missing or ambiguous"
    uploaded = sum(video[c][p] == "frames=1 pixels=pass texture=pass error=none"
                   for c in CODECS for p in PREFS[:2])
    # A preference and valid pixels alone cannot establish decoder identity.
    pref_pixels = sum(bool(re.fullmatch(r"frames=1 pixels=pass texture=(pass|none) error=none",
                                        video[c]["prefer-hardware"])) for c in CODECS)
    return dict(page_complete=done, fault=faults, webgl=gl, video=video,
                uploads=uploaded, hardware_preference_pixels=pref_pixels,
                load_errors=re.findall(r"\[CEF-BROWSER\] load error (-?\d+)", text))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    runs = []
    seen = set()
    for path in args.logs:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen:
            parser.error(f"repeated serial capture {path}")
        seen.add(digest)
        runs.append(dict(file=path.name, sha256=digest, **analyze(data.decode("latin-1"))))
    ready = sum(all(r["webgl"].values()) and r["uploads"] == 4 for r in runs)
    print(json.dumps(dict(attempts=len(runs), complete=sum(r["page_complete"] for r in runs),
                          both_gl_and_four_uploads=ready,
                          hardware_preference_pixels=sum(r["hardware_preference_pixels"] for r in runs),
                          runs=runs), indent=2))
    return int(ready != len(runs))


if __name__ == "__main__":
    raise SystemExit(main())
