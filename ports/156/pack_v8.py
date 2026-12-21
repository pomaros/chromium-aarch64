# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Resolve Clang's optional C++ TLS initializer slots at final AROS link."""

import mmap
import shutil
import struct

from pack_arm64 import REL, SH, SYM, check


def package(source, output):
    # No dynamic binding is possible after the last static link. Every absent
    # weak initializer has address zero. Share one read-only-by-convention
    # zero slot at the end of BSS and keep the original ADRP/LDR registers.
    tmp = output.with_name(output.name + ".partial")
    shutil.copyfile(source, tmp)
    with tmp.open("r+b") as f, mmap.mmap(f.fileno(), 0) as b:
        check(
            b[:9] == b"\x7fELF\x02\x01\x01\x0f\x01"
            and struct.unpack_from("<HH", b, 16) == (1, 183),
            "expected AROS AArch64 ET_REL",
        )
        at = struct.unpack_from("<Q", b, 40)[0]
        size, count = struct.unpack_from("<HH", b, 58)
        check(size == SH.size, "unexpected section size")
        s = [SH.unpack_from(b, at + i * size) for i in range(count)]
        (i,) = [j for j, x in enumerate(s) if x[1] == 8 and x[2] == 3]
        check(s[i][8] >= 8, "unaligned BSS")
        slot = (s[i][5] + 7) & -8
        pairs = {}
        for a in s:
            if a[1] != 4:
                continue
            t = s[a[6]]
            z = s[t[6]][4]
            sym = next(
                j
                for j in range(t[5] // 24)
                if SYM.unpack_from(b, t[4] + 24 * j)[1:5] == (3, 0, i, 0)
            )
            for pos in range(a[4], a[4] + a[5], 24):
                off, info, add = REL.unpack_from(b, pos)
                k = info & 0xFFFFFFFF
                if k not in (311, 312):
                    continue
                nm, typ, _, idx, val, _ = SYM.unpack_from(b, t[4] + (info >> 32) * 24)
                check(
                    typ == 32
                    and not idx
                    and not val
                    and not add
                    and b[z + nm : z + nm + 4] == b"_ZTH",
                    "unsupported GOT relocation",
                )
                pairs.setdefault(info >> 32, [0, 0])[k - 311] += 1
                REL.pack_into(b, pos, off, (sym << 32) | {311: 275, 312: 286}[k], slot)
        check(all(hi == lo for hi, lo in pairs.values()), "unpaired GOT relocation")
        if pairs:
            struct.pack_into("<Q", b, at + i * size + 32, slot + 8)
    tmp.replace(output)
