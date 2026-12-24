/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 John Knipper
 *
 * videodecoder.library: video decoding by the machine's own hardware.
 * A program that finds no library, or no decoder for its stream, decodes in
 * software. The interface names no hardware, so every machine can bring its
 * own library.
 */
#ifndef LIBRARIES_VIDEODECODER_H
#define LIBRARIES_VIDEODECODER_H
#include <exec/types.h>

#define VIDEODECODERNAME "videodecoder.library"

/* Codecs */
#define VDCODEC_VP9_PROFILE0 1          /* 8 bits, 4:2:0 */
#define VDCODEC_H264 2                  /* Baseline to High, 8 bits, 4:2:0, progressive */

/* Results */
#define VDERR_OK 0
#define VDERR_UNSUPPORTED 1             /* a valid stream, not for this hardware */
#define VDERR_DATA 2                    /* damaged, or not starting at a key frame */
#define VDERR_BUSY 3                    /* the hardware serves another program */
#define VDERR_MEMORY 4
#define VDERR_DEVICE 5                  /* the hardware failed and was reset */
#define VDERR_STOPPED 6                 /* the picture function returned FALSE */

/* What a container holds for one picture: a VP9 frame or superframe, or an
 * H.264 access unit with start codes (Annex B). Parameter sets go in front of
 * the first key frame. */
struct VideoPacket {
    const UBYTE *vk_Data;
    ULONG vk_Size;
    UQUAD vk_Tag;                       /* returned with the picture */
};

/* One decoded picture, NV12: a luma plane, then one plane of Cb and Cr
 * pairs with half the lines. Rows are vp_Pitch bytes apart. */
struct VideoPicture {
    ULONG vp_Width, vp_Height, vp_Pitch;
    UWORD vp_Matrix;                    /* ISO/IEC 23091-2 matrix coefficients: */
                                        /* 1 BT.709, 6 BT.601, 9 BT.2020, 2 unknown */
    UWORD vp_FullRange;                 /* 0: 16-235, 1: 0-255 */
    const UBYTE *vp_Luma, *vp_Chroma;
    UQUAD vp_Tag;                       /* of its packet, often an earlier one */
};

/* Called on the decoding task for each picture to show, in display order.
 * The planes belong to the decoder again when it returns. */
typedef BOOL (*VideoPictureFunc)(APTR user, const struct VideoPicture *picture);

#endif
