# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
import base64
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import struct
import subprocess
import tempfile
import time
import unittest

PORT = Path(__file__).resolve().parents[1] / "ports/156"
PAGE = PORT / "probes/video-planes.html"
CHECK = runpy.run_path(str(PORT / "check-video-planes.py"))
CLIPS = json.loads(re.search(r"^const clips = (.*);$", PAGE.read_text(), re.M)[1])
RENDERER = "ANGLE (Mesa, Vulkan 1.4.363 (Apple M1 (G13G B1) (0x00000000)), Honeykrisp-26.3.0)"


class Planes(unittest.TestCase):
    def test_strict_serial(self):
        rows = ["START secure=true", "renderer=" + RENDERER, *CHECK["EXPECTED"], "DONE"]
        text = "\n".join("12:01:02.103 " + CHECK["PREFIX"] + s for s in rows)
        analyze = CHECK["analyze"]
        self.assertTrue(analyze(text)["passed"])
        self.assertTrue(analyze(text, require_full=True)["passed"])
        self.assertFalse(analyze(text, require_surfaces=True)["passed"])
        padded = text
        for i,full in enumerate(CHECK["EXPECTED"]):
            extra = CHECK["SURFACES"][2*i+1]
            padded = padded.replace(full, full + "\n" + CHECK["PREFIX"] + extra)
        self.assertTrue(analyze(padded, require_surfaces=True)["passed"])
        for bad in (padded.replace("90720","90719"), padded.replace("160,80,96","160,80,80"),
                    padded.replace("2,4,126,90","0,0,126,90"), padded.replace("NV12-synthetic","NV12")):
            self.assertFalse(analyze(bad)["passed"])
        old = text.replace("samples=98304", "samples=32")
        self.assertTrue(analyze(old)["passed"])
        self.assertFalse(analyze(old)["full_frame"])
        self.assertFalse(analyze(old, require_full=True)["passed"])
        for bad in (text.replace("samples=98304", "samples=32", 1), text.replace("Apple M1", "SwiftShader"), text.replace("secure=true", "secure=false"),
                    text.replace("frames=8", "frames=7"), text.replace("samples=98304", "samples=0"),
                    text.replace("DONE", "failed=timeout"), text + "\n" + text,
                    text + "\n[exec] ALERT 0x80000000", text + "\n[CEF-BROWSER] load error -102"):
            self.assertFalse(analyze(bad)["passed"], bad)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg needed")
    def test_bitstreams(self):
        self.assertEqual(tuple(CLIPS), CHECK["CODECS"])
        colors = [(255,0,0), (0,255,0), (0,0,255), (255,255,0),
                  (255,255,255), (0,0,0), (0,255,255), (255,0,255)]
        for codec, encoded in CLIPS.items():
            with self.subTest(codec=codec):
                frames = [base64.b64decode(x, validate=True) for x in encoded]
                self.assertEqual(len(frames),8)
                if codec.startswith("vp09"):
                    fmt = "ivf"
                    data = struct.pack("<4sHH4sHHIIII", b"DKIF",0,32,b"VP90",128,96,24,1,8,0)
                    data += b"".join(struct.pack("<IQ",len(f),i)+f for i,f in enumerate(frames))
                else:
                    fmt = "h264"
                    data = b"".join(frames)
                    self.assertEqual(re.search(rb"\x00\x00\x01\x67(.{3})",data,re.S)[1].hex(),
                                     codec.split(".")[1])
                args = ["-v","error","-f",fmt,"-i","pipe:0"]
                info = subprocess.check_output(["ffprobe",*args,"-show_entries",
                                                "frame=key_frame,pix_fmt","-of","json"],input=data)
                decoded = json.loads(info)["frames"]
                self.assertEqual([x["key_frame"] for x in decoded],[1]+[0]*7)
                self.assertEqual({x["pix_fmt"] for x in decoded},{"yuv420p"})
                image = subprocess.check_output(["ffmpeg",*args,"-f","rawvideo","-pix_fmt","rgb24",
                                                 "pipe:1"],input=data)
                self.assertEqual(len(image),8*128*96*3)
                for i in range(8):
                    for y in range(96):
                        for x in range(128):
                            q = (y//48)*2 + x//64
                            offset = ((i*96 + y)*128 + x)*3
                            expected = colors[(i+q)%8]
                            actual = image[offset:offset+3]
                            if any(abs(a-b)>12 for a,b in zip(expected,actual)):
                                self.fail((codec,i,x,y,expected,list(actual)))

    @unittest.skipUnless(os.environ.get("CHROME"), "set CHROME for the software control")
    def test_software_control(self):
        cases = [
            ("original", "", "", None),
            ("stale", "await draw(frame,i);", "await draw(frames[0],i);", "frame=1 x=0 y=0 "),
            ("chroma", "p/2,0)", "min(p+ivec2(1,0),ivec2(127,95))/2,0)",
             "frame=0 x=63 y=0 "),
            ("origin", "visibleRect:crop", "visibleRect:{...crop,x:0}", "unexpected frame format or crop"),
            ("stride", "bytes,plane.offset,plane.stride", "bytes,plane.offset,i===2 && options ? 80 : plane.stride",
             "frame=0 x="),
            ("uv-order", "texelFetch(uv,p/2,0).rg", "texelFetch(uv,p/2,0).gr", "frame=0 x=0 y=0 "),
            ("corner", "    if (gl.isContextLost()", "    pixels[0] = 255; if (gl.isContextLost()",
             "frame=0 x=0 y=95 "),
        ]
        for name,old,new,error in cases:
            with self.subTest(case=name), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                page,log = Path(tmp)/"page.html",Path(tmp)/"browser.log"
                text = PAGE.read_text().replace(old,new)
                page.write_text(text)
                cmd = [os.environ["CHROME"],"--headless","--no-first-run","--disable-sync",
                       "--disable-background-networking","--disable-component-update",
                       "--no-default-browser-check","--enable-logging=stderr","--use-angle=swiftshader",
                       "--user-data-dir="+str(Path(tmp)/"profile"),page.as_uri()]
                with log.open("wb") as stream:
                    proc = subprocess.Popen(cmd,stdout=stream,stderr=stream)
                    try:
                        deadline = time.monotonic()+15
                        while time.monotonic()<deadline:
                            data = log.read_text(errors="replace")
                            if "PLANES1 DONE" in data or "PLANES1 failed=" in data or proc.poll() is not None:
                                break
                            time.sleep(.1)
                    finally:
                        proc.terminate()
                        proc.wait(timeout=6)
                events = re.findall(r'INFO:CONSOLE:\d+\] "PLANES1 ([^"]+)"',data)
                self.assertTrue(any("SwiftShader" in s for s in events), events)
                if error:
                    self.assertTrue(any("failed=Error: " + error in s for s in events),events)
                    self.assertNotIn("DONE",events)
                else:
                    self.assertEqual(events[2:],[*CHECK["SURFACES"],"DONE"])


if __name__ == "__main__":
    unittest.main()
