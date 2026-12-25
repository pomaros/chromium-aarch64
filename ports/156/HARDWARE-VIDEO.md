# Video hardware

Chromium decodes VP9, H.264 and HEVC on the machine's own video hardware through
`videodecoder.library`, VP9 and HEVC with 10 bits as well. The library belongs to the system, not to Chromium: each
machine brings its own, and any program can use it. This repository has the
interface and Chromium's side of it, not a library for a particular machine.

- [videodecoder.h](videodecoder/videodecoder.h) and
  [videodecoder.conf](videodecoder/videodecoder.conf): the interface, six calls.
- `hardware-video.patch`: `ArosVideoDecoder` in Chromium's `media/filters`.
- `video-plane.patch`: videos shown by the display itself, where it can.

## What Chromium does with it

Chromium asks for the hardware when a video starts. It goes on with its software
decoder, without a message to the user, when

- there is no library;
- the library declines the stream or the hardware is busy;
- the video is lower than 360 lines, where Chromium prefers software;
- the first picture fails.

HEVC has no software decoder in Chromium. A page is told that the browser plays
HEVC only when the library opens a decoder for it, so sites choose another format
on a machine without one.

`--disable-accelerated-video-decode` turns the hardware off.

The decoder has a thread of its own, because the library wants every call from
the task that opened it and a call returns when the picture is ready. A picture
is copied once into a Chromium frame.

## Video on a plane of the display

A display can show a video itself: it takes the decoded picture from memory,
converts its colours and scales it, below the picture of the desktop. Chromium
uses that through `cgxvideo.library` (`video-plane.patch`). The page then has the
colour key where the video goes, and the graphics chip does nothing for a video
that plays.

The largest video of a page goes on the plane when it is entirely in the window,
opaque and not rotated, when nothing translucent covers it, and when the library
says with `VOA_Shown` that the display can show it. Otherwise the page draws it as
before. Controls that fade in over a video bring it back into the page until they
are gone. HDR videos stay in the page, where Chromium converts them.

The library has to take NV12 or P010, `VOA_UseColorKey`, and give the key
0x00080008. A screenshot has the colour key in place of the video.

On an M1, share of one core for all of Chromium, in a window at 60 frames per
second:

| | Plane | Page |
| --- | ---: | ---: |
| H.264 1920x1080 | 11 % | 18 % |
| VP9 1920x1080, 10 bits | 15 % | 31 % |

In full screen at 3840x2160 the display takes 60 pictures a second. Over 195 seconds,
with the changes to full screen and back, 59 of 11687 pictures were dropped. In the
page it is 5 to 10 of 60 in a second.

Changing between plane and page leaves out the frames whose texture has no picture
yet, so that no old picture shows. No log and no screenshot tells whether the plane is
really visible: look at the display, or film it.

## Write a library for another machine

A library may support one codec only: `OpenVideoDecoder` declines the others.
Chromium wants version 2 of the interface. H.264 and HEVC need the
[media build](README.md#optional-avc-and-aac-build).

`DecodeVideoPacket` gets one packet as the container has it. For VP9 that can be
a superframe with hidden pictures. For H.264 and HEVC it is one access unit with start
codes (Annex B), and the parameter sets come with the key frames. Call `show` for
each picture to display, before returning, with a linear image: NV12 for 8 bits,
P010 for 10 bits. `vp_Format` says which.

Show pictures in display order. H.264 and HEVC pictures often leave with a later packet,
so give each one the tag of its own packet. A call without a packet marks the end
of the stream: show what is still held. Return a result and never wait
without a limit: Chromium waits with you.

Refuse in `OpenVideoDecoder` what the hardware cannot do at all, and return
`VDERR_UNSUPPORTED` or `VDERR_DATA` at the first packet for a stream that turns
out not to fit.

Expect several decoders at a time. A page can hold many videos, and a paused one
keeps its decoder. If the hardware serves one stream only, answer `VDERR_BUSY`
to the others, and those are decoded in software.

Compare every picture with a software decoder before trying a browser. The
[VP9 test vectors](https://storage.googleapis.com/downloads.webmproject.org/test/vpx/)
cover resizing, hidden pictures, tiles and scaled references. For H.264 there are
the [ITU conformance streams](https://fate-suite.ffmpeg.org/h264-conformance/),
to compare with ffmpeg.

## Measured on an M1

Big Buck Bunny, 60 frames per second, 14 seconds in a window, 24 December 2026.
Processor use is the whole system, 100 % is one core.

| | Hardware | Dropped | Software | Dropped |
| --- | ---: | ---: | ---: | ---: |
| VP9 1280x720 | 26 % | 4 | 48 % | 1 |
| VP9 1920x1080 | 41 % | 1 | 84 % | 1 |
| VP9 3840x2160 | 67 % | 2 | 335 % | 17 |
| H.264 1280x720 | 30 % | 3 | 33 % | 3 |
| H.264 1920x1080 | 31 % | 2 | 47 % | 3 |
| H.264 3840x2160 | 62 % | 2 | not measured | |

About 850 pictures each for VP9 and 670 for H.264. Two 1080p videos and one of 720p together, all at 60
frames per second, take 42 % of one core. The library gives the same pictures as libvpx, bit for
bit, on the three VP9 files and on 30 of libvpx's test vectors. For H.264 it gives
the same pictures as ffmpeg on 99 of the 195 ITU streams. It declines the other
96: interlaced, more than 8 bits, other chroma formats, slice groups, SP slices.

HEVC and 10-bit VP9 play from the same library. In an HEVC Main 10 video and a
10-bit VP9 video the browser dropped 5 of 1204 and 2 of 724 pictures, and the
colours read back from the page are those of the source.
