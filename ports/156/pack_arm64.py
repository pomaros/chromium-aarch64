#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 John Knipper
"""Convert a zero-based LLD executable with PIC veneers into an AROS module.

Keep resolved PC-relative branches inside the same RX span. Separate writable
data and restore AROS dynamic TLS descriptors after LLD's local-exec relaxation.
"""

import collections
import mmap
import struct
import sys
from pathlib import Path

SH = struct.Struct("<IIQQQQIIQQ")
SYM = struct.Struct("<IBBHQQ")
REL = struct.Struct("<QQq")
WORD = struct.Struct("<I")


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def package(source, output):
    with source.open("rb") as f:
        b = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    check(
        b[:6] == b"\x7fELF\x02\x01"
        and struct.unpack_from("<HH", b, 16) == (2, 183)
        and not any(b[24:32]),
        "expected AArch64 ET_EXEC at zero",
    )
    at = struct.unpack_from("<Q", b, 40)[0]
    size, count, idx = struct.unpack_from("<HHH", b, 58)
    check(size == SH.size and 0 < idx < count, "unexpected section numbering")
    sections = [SH.unpack_from(b, at + i * size) for i in range(count)]
    names = sections[idx][4]

    def name(sh):
        start = names + sh[0]
        return b[start : b.find(b"\0", start)].decode()

    alloc = {name(s): s for s in sections if s[2] & 2 and s[5]}
    check(
        set(alloc)
        <= {
            ".text",
            "malloc_hook",
            ".rodata",
            ".eh_frame",
            ".gcc_except_table",
            "flags_help_cold",
            "protodesc_cold",
            ".data",
            ".bss",
            ".got",
            ".tdata",
            ".tbss",
        },
        list(alloc),
    )
    data, bss, tls, tbss = (alloc[k] for k in (".data", ".bss", ".tdata", ".tbss"))
    check(alloc[".text"][3] == 0 and bss[1] == tbss[1] == 8, "layout")
    ends = [s[3] + s[5] for s in alloc.values() if s not in (data, bss, tls, tbss)]
    check(max(ends) < 2**32 and max(ends) <= len(b), "invalid RX extent")
    code = bytearray(max(ends))
    writable = b[data[4] : data[4] + data[5]]
    tls_size = tbss[3] + tbss[5] - tls[3]
    local = bytearray(tls_size)
    local[: tls[5]] = b[tls[4] : tls[4] + tls[5]]
    dest = {}
    for i, s in enumerate(sections):
        if not s[2] & 2 or not s[5]:
            continue
        if s == data:
            dest[i] = (2, data[3])
        elif s == bss:
            dest[i] = (3, bss[3])
        elif s in (tls, tbss):
            dest[i] = (4, tls[3])
        else:
            check(s[1] == 1, name(s))
            code[s[3] : s[3] + s[5]] = b[s[4] : s[4] + s[5]]
            dest[i] = (1, 0)
    got = alloc.get(".got")
    if got:
        check(
            not any(code[got[3] : got[3] + got[5]]),
            "nonzero GOT needs runtime relocation",
        )
    syms = bytearray(24)
    for i in (1, 2, 3):
        syms += SYM.pack(0, 3, 0, i, 0, 0)
    descriptors = {}
    relocs = {i: bytearray() for i in (1, 2, 4)}
    stats = collections.Counter()
    for r in sections:
        if r[1] != 4 or r[7] not in dest:
            continue
        src, bias = dest[r[7]]
        sec = sections[r[7]]
        tab = sections[r[6]]
        strings = sections[tab[6]]
        check(
            b.find(b"\0__AArch64AbsLongThunk_", strings[4], strings[4] + strings[5])
            == -1,
            "absolute thunk",
        )
        pending = []
        for pos, info, add in REL.iter_unpack(memoryview(b)[r[4] : r[4] + r[5]]):
            kind = info & 0xFFFFFFFF
            if not kind:
                continue
            stats[kind] += 1
            index = info >> 32
            off = pos - bias
            check(
                sec[3] <= pos < sec[3] + sec[5] and index < tab[5] // 24,
                "bad relocation",
            )
            nm, st, _, si, value, _ = SYM.unpack_from(b, tab[4] + index * 24)
            weak = si == 0 and st >> 4 == 2 and value == 0
            if kind in (311, 312):
                check(
                    weak
                    and got
                    and not add
                    and src == 1
                    and b[strings[4] + nm : strings[4] + nm + 4] == b"_ZTH",
                    "unsupported GOT",
                )
                continue
            if kind in (282, 283):
                check(src == 1 and (weak or dest[si][0] == 1), "external branch")
                ins = WORD.unpack_from(code, off)[0]
                check(ins >> 26 == (37 if kind == 283 else 5), "branch opcode")
                if weak:
                    check(ins & 0x3FFFFFF == 1, "weak call destination")
                else:
                    delta = ((ins & 0x3FFFFFF) ^ 0x2000000) - 0x2000000
                    target = off + 4 * delta
                    if target != value + add:
                        check(0 <= target < len(code) - 11, "thunk extent")
                        op, op2, op3 = struct.unpack_from("<III", code, target)
                        if op >> 26 == 5:
                            final = target + 4 * ((op ^ 0x16000000) - 0x2000000)
                        else:
                            check(
                                op & 0x9F00001F == 0x90000010
                                and op2 & 0xFFC003FF == 0x91000210
                                and op3 == 0xD61F0200,
                                f"unknown thunk at {target:x} for {pos:x}",
                            )
                            pages = ((op >> 29) & 3) | (((op >> 5) & 0x7FFFF) << 2)
                            final = (
                                (target & ~4095)
                                + (((pages ^ 0x100000) - 0x100000) << 12)
                                + ((op2 >> 10) & 4095)
                            )
                        check(
                            final == value + add,
                            f"thunk destination {final:x} expected {value + add:x}",
                        )
                        stats["veneers"] += 1
                continue
            if weak or si == 0xFFF1:
                check(kind in (257, 264, 266, 268, 269), ("absolute", kind))
                continue
            dst, base = dest[si]
            if kind in (562, 563, 564, 569):
                check(
                    src == 1 and dst == 4 and 0 <= value + add < tls_size, "TLS target"
                )
                check(kind == (562, 563, 564, 569)[len(pending)], "descriptor order")
                pending.append((off, value + add))
                if kind != 569:
                    continue
                start = off - 12
                check(
                    pending == [(start + i * 4, value + add) for i in range(4)],
                    "split TLS",
                )
                words = struct.unpack_from("<IIII", code, start)
                check(
                    words[0] & 0xFFE0001F == 0xD2A00000
                    and words[1] & 0xFFE0001F == 0xF2800000
                    and words[2:] == (0xD503201F, 0xD503201F),
                    "unexpected TLS relaxation",
                )
                if value + add not in descriptors:
                    descriptors[value + add] = len(syms) // 24
                    syms += SYM.pack(0, 6, 0, 4, value + add, 0)
                struct.pack_into(
                    "<IIII", code, start, 0x90000000, 0xF9400001, 0x91000000, 0xD63F0020
                )
                for j, k in enumerate((562, 563, 564, 569)):
                    relocs[1] += REL.pack(
                        start + 4 * j, (descriptors[value + add] << 32) | k, 0
                    )
                pending = []
                continue
            if kind in (260, 261, 275, 277, 286, 299) and src == dst == 1:
                continue
            check(kind in (257, 260, 264, 266, 268, 269) and dst != 4, (kind, src, dst))
            relocs[src] += REL.pack(off, (dst << 32) | kind, value + add - base)
        check(not pending, "incomplete descriptor")
    check(
        stats[283] and stats[562] and stats[311] == stats[312],
        "missing relocation evidence",
    )
    print(stats, len(descriptors), flush=True)
    metadata = [
        (".text", 1, 6, code, 0, 0, 4096, 0),
        (".data", 1, 3, writable, 0, 0, data[8], 0),
        (".bss", 8, 3, bss[5], 0, 0, bss[8], 0),
        (".tdata", 1, 0x403, local, 0, 0, max(tls[8], tbss[8]), 0),
        (".rela.text", 4, 64, relocs[1], 8, 1, 8, 24),
        (".rela.data", 4, 64, relocs[2], 8, 2, 8, 24),
        (".rela.tdata", 4, 64, relocs[4], 8, 4, 8, 24),
        (".symtab", 2, 0, syms, 9, len(syms) // 24, 8, 24),
        (".strtab", 3, 0, b"\0", 0, 0, 1, 0),
    ]
    labels = b"\0" + b"".join(x[0].encode() + b"\0" for x in metadata) + b".shstrtab\0"
    metadata.append((".shstrtab", 3, 0, labels, 0, 0, 1, 0))
    header = bytearray(b[:64])
    header[7:9] = bytes([15, 1])
    struct.pack_into("<H", header, 16, 1)
    struct.pack_into("<QQ", header, 24, 0, 0)
    struct.pack_into("<HHHHHH", header, 52, 64, 0, 0, 64, 11, 10)
    tmp = output.with_name(output.name + ".partial")
    with tmp.open("wb") as f:
        f.write(header)
        headers = [bytes(64)]
        for label, typ, flags, content, link, info, align, size in metadata:
            f.write(bytes(-f.tell() % align))
            here = f.tell()
            if typ != 8:
                f.write(content)
            headers.append(
                SH.pack(
                    labels.index(label.encode() + b"\0"),
                    typ,
                    flags,
                    0,
                    here,
                    content if typ == 8 else len(content),
                    link,
                    info,
                    align,
                    size,
                )
            )
        f.write(bytes(-f.tell() % 8))
        table = f.tell()
        f.write(b"".join(headers))
        f.seek(40)
        f.write(struct.pack("<Q", table))
    tmp.chmod(0o755)
    tmp.replace(output)


if __name__ == "__main__":
    package(Path(sys.argv[1]), Path(sys.argv[2]))
