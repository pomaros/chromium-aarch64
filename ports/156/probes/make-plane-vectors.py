#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Regenerate the two embedded eight-frame I420 clips with FFmpeg."""
import base64
import json
from pathlib import Path
import re
import struct
import subprocess

# BT.601 studio-range samples. Every frame has a different quadrant pattern.
YUV = [(81,90,240), (145,54,34), (41,240,110), (210,16,146),
       (235,128,128), (16,128,128), (170,166,16), (106,202,222)]


def source():
    for frame in range(8):
        for plane, width in enumerate((128,64,64)):
            for row in (0,2):
                half = [YUV[(frame + row + x) % 8][plane] for x in (0,1)]
                yield (bytes([half[0]]) * (width//2) +
                       bytes([half[1]]) * (width//2)) * (3*width//8)


def encode(*options):
    return subprocess.check_output([
        'ffmpeg','-v','error','-f','rawvideo','-pix_fmt','yuv420p',
        '-s','128x96','-r','24','-i','pipe:0','-an','-threads','1',
        '-g','60','-colorspace','smpte170m','-color_range','tv',*options,'pipe:1'
    ],input=b''.join(source()))


def vectors():
    vp9 = encode('-c:v','libvpx-vp9','-lossless','1','-lag-in-frames','0',
                 '-auto-alt-ref','0','-f','ivf')
    frames = []
    pos = 32
    while pos < len(vp9):
        size, pts = struct.unpack_from('<IQ',vp9,pos)
        assert pts == len(frames)
        pos += 12
        frames.append(vp9[pos:pos+size])
        pos += size
    assert pos == len(vp9) and len(frames) == 8
    avc = encode('-c:v','libx264','-profile:v','baseline','-level:v','3.0',
                 '-qp','10','-x264-params','aud=1:scenecut=0:bframes=0',
                 '-bsf:v','filter_units=remove_types=6','-f','h264')
    units = [u for u in re.split(rb'(?=\x00\x00\x00\x01\x09)',avc) if u]
    assert len(units) == 8
    sps = re.search(rb'\x00\x00\x01\x67(.{3})',units[0],re.S)
    assert sps and sps[1][0] == 66
    return {'vp09.00.10.08': frames, 'avc1.' + sps[1].hex(): units}


if __name__ == '__main__':
    page = Path(__file__).with_name('video-planes.html')
    encoded = {c:[base64.b64encode(frame).decode('ascii') for frame in frames]
               for c,frames in vectors().items()}
    text, count = re.subn(r'^const clips = .*;$', 'const clips = ' +
                          json.dumps(encoded,separators=(',',':')) + ';',
                          page.read_text(), flags=re.M)
    assert count == 1
    page.write_text(text,encoding='ascii')
