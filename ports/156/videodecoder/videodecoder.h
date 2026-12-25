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
#define VDCODEC_VP9 1                   /* profiles 0 (8 bits) and 2 (10 bits) */
#define VDCODEC_H264 2                  /* Baseline to High, 8 bits, 4:2:0, progressive */
#define VDCODEC_HEVC 3                  /* Main and Main 10, progressive */

/* Picture formats. Both have a luma plane, then one plane of Cb and Cr pairs
 * with half the lines and half the pairs. */
#define VDFORMAT_NV12 1                 /* a byte for each sample */
#define VDFORMAT_P010 2                 /* 16 bits, little endian: 10 bits of value, */
                                        /* then six zero bits */

/* Results */
#define VDERR_OK 0
#define VDERR_UNSUPPORTED 1             /* a valid stream, not for this hardware */
#define VDERR_DATA 2                    /* damaged, or not starting at a key frame */
#define VDERR_BUSY 3                    /* the hardware serves another program */
#define VDERR_MEMORY 4
#define VDERR_DEVICE 5                  /* the hardware failed and was reset */
#define VDERR_STOPPED 6                 /* the picture function returned FALSE */

/* What a container holds for one picture: a VP9 frame or superframe, or an
 * H.264 or HEVC access unit with start codes (Annex B). Parameter sets go in
 * front of the first key frame. */
struct VideoPacket {
    const UBYTE *vk_Data;
    ULONG vk_Size;
    UQUAD vk_Tag;                       /* returned with the picture */
};

/* One decoded picture. Rows are vp_Pitch bytes apart. The format follows the
 * stream, which may change it at a key frame. The colour description has the
 * code points of ISO/IEC 23091-2, 2 when the stream does not tell. VP9 only
 * has a matrix. */
struct VideoPicture {
    ULONG vp_Width, vp_Height, vp_Pitch;
    UWORD vp_Matrix;                    /* 1 BT.709, 6 BT.601, 9 BT.2020 */
    UWORD vp_FullRange;                 /* 0: 16-235, 1: 0-255, or four times that */
    const UBYTE *vp_Luma, *vp_Chroma;
    UQUAD vp_Tag;                       /* of its packet, often an earlier one */
    /* Since version 2 */
    ULONG vp_Format;                    /* VDFORMAT_... */
    UWORD vp_Primaries;                 /* 1 BT.709, 9 BT.2020, 12 Display P3 */
    UWORD vp_Transfer;                  /* 1 BT.709, 13 sRGB, 16 PQ, 18 HLG */
};

/* Called on the decoding task for each picture to show, in display order.
 * The planes belong to the decoder again when it returns. */
typedef BOOL (*VideoPictureFunc)(APTR user, const struct VideoPicture *picture);

#endif
