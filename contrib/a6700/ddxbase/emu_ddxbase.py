"""Assemble and end-to-end Unicorn Thumb-2 emulate the A6700 2.00 `ddxbase_a6700_v1` dead/hot-pixel fix.

Hooks a single 4-byte-aligned word at 0x8c45e0 inside 0x8c44de (the sole caller of 0x8c3ad8
in ILCE-6700 2.00 cpapp-b.bin) to branch into the dead-zero text-tail cave at 0xc12f40 (< 0xc13000).

When drive_mode (ignoring 0x2010) is 0x0820/0x0880/0x08c0 (covering 0x820, 0x830, 0x880, 0x890,
0x8c0, 0x8d0, 0x2820, 0x2830, 0x28c0, 0x28d0), defect correction is active, the Backup entry is
not already BASE (attr_flags & 2 == 0), and runtime rect_h > 3348 mismatches the Backup entry's
rect_h, the cave calls Sony's own 0x8c4746 for BASE (0x8000, preserving flip_v/flip_h and setting
hwid2=0x10). If a valid BASE entry is found (desc_base.attr_flags & 2 != 0), it passes desc_base
to 0x8c3ad8; otherwise it falls back gracefully to the original desc.

Enforces MMU permissions in Unicorn: XN=0 (UC_PROT_READ | UC_PROT_EXEC) strictly below 0xc13000
and UC_PROT_READ only on .rodata >= 0xc13000.

OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from unicorn import arm_const as R

CP_SHA256 = "61b7fe5c0ce227ea865d799b81fe77ae359b7c5dcd39d13c9c2241d9cad23559"
BASE = 0x108000
TEXT_END = 0xC13000

LIVE = 0x8C45E0          # 4-byte aligned: stock `mov r3, r5` (2B) + hi16 of `bl 0x8c3ad8` (2B)
RESUME = 0x8C45E6        # `add sp, #0x3c; pop.w {r8,sb,sl,fp}; pop {r4,r5,r6,r7,pc}`
CAVE = 0xC12F40          # 192B window in dead-zero .text tail 0xc12d68..0xc13000 (strictly < 0xc13000)
CAVE_MAX = 0xC0          # 192 bytes max (0xc12f40..0xc13000)

FN_LOOKUP_DESC = 0x8C4746
FN_LOAD_DDX = 0x8C3AD8
TBL_FACTORY = 0x17BDCA4
TBL_USER = 0x17BFD94
ENABLE_FLAG = 0x17BD984
DISABLE_BYTE = 0x1A4DF24
GEN_BYTE = 0x19F5A5C
SENS_CFG_BYTE = 0x1FC7BD0


def find_cpapp(cli_path=None):
    cands = []
    if cli_path:
        cands.append(Path(cli_path))
    if os.environ.get("A6700_CPAPP_B"):
        cands.append(Path(os.environ["A6700_CPAPP_B"]))
    if os.environ.get("A6700_FW_DIR"):
        fw_dir = Path(os.environ["A6700_FW_DIR"])
        cands.extend([fw_dir / "cpapp-b.bin", fw_dir / "nflasha8/cpapp-b.bin", fw_dir / "nflasha8_unpacked/cpapp-b.bin"])
    cands.append(Path.home() / ".paradev/a6700fw/out/firmware.tar_unpacked/0700_part_image/dev/nflasha8_unpacked/cpapp-b.bin")
    for p in cands:
        if p.is_file():
            return p
    raise FileNotFoundError("A6700 2.00 cpapp-b.bin not found; pass path or set A6700_CPAPP_B / A6700_FW_DIR")


def enc_thumb_bw(src, dst, link=False):
    """Encode a 32-bit Thumb-2 B.W (link=False) or BL (link=True) from src to dst."""
    off = dst - (src + 4)
    assert -(1 << 24) <= off < (1 << 24) and (off & 1) == 0, f"out of range: {src:#x} -> {dst:#x}"
    s = (off >> 24) & 1
    i1 = (off >> 23) & 1
    i2 = (off >> 22) & 1
    j1 = (~(i1 ^ s)) & 1
    j2 = (~(i2 ^ s)) & 1
    imm10 = (off >> 12) & 0x3FF
    imm11 = (off >> 1) & 0x7FF
    hw1 = 0xF000 | (s << 10) | imm10
    hw2 = (0xD000 if link else 0x9000) | (j1 << 13) | (j2 << 11) | imm11
    return struct.pack("<HH", hw1, hw2)


def assemble_cave():
    """Assemble the Thumb-2 cave at CAVE using zig cc and patch exact PC-relative BL/B.W targets."""
    asm_src = """
    .syntax unified
    .thumb
    .text
    .global _start
_start:
    mov     r3, r5
    ldr     ip, [r6, #0]
    bic     ip, ip, #0x2000
    bic     ip, ip, #0x0010
    cmp     ip, #0x0820
    beq     .Lcheck
    cmp     ip, #0x0880
    beq     .Lcheck
    cmp     ip, #0x08c0
    bne     .Lfast

.Lcheck:
    ldr     ip, [r2, #0]
    movw    lr, #0xffff
    cmp     ip, lr
    beq     .Lfast
    ldrb    ip, [r2, #0x14]
    tst     ip, #2
    bne     .Lfast
    ldrh    ip, [r3, #0]
    movw    lr, #0x0d14
    cmp     ip, lr
    bls     .Lfast
    ldrh    lr, [r2, #0x1c]
    cmp     ip, lr
    beq     .Lfast

    push    {r0, r1, r2, r3}
    sub     sp, #0x28
    movs    r0, #0
    movs    r1, #0
    strd    r0, r1, [sp, #0x00]
    strd    r0, r1, [sp, #0x08]
    strd    r0, r1, [sp, #0x10]
    strd    r0, r1, [sp, #0x18]
    mov.w   r0, #0x8000
    str     r0, [sp, #0x20]
    ldrb    r0, [r6, #4]
    and     r0, r0, #0x60
    orr     r0, r0, #0x10
    strb    r0, [sp, #0x24]

    mov     r0, sp
    add     r1, sp, #0x20
    mov     r2, sb
.global _p_bl_lookup
_p_bl_lookup:
    nop.w

    ldrb    ip, [sp, #0x14]
    add     lr, sp, #0x28
    ldm     lr, {r0, r1, r2, r3}
    tst     ip, #2
    it      ne
    movne   r2, sp
.global _p_bl_load_base
_p_bl_load_base:
    nop.w
    add     sp, #0x38
.global _p_bw_resume_base
_p_bw_resume_base:
    nop.w

.Lfast:
.global _p_bl_load_fast
_p_bl_load_fast:
    nop.w
.global _p_bw_resume_fast
_p_bw_resume_fast:
    nop.w
    .balign 4
"""
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        s_file = tdp / "cave.s"
        o_file = tdp / "cave.o"
        s_file.write_text(asm_src, encoding="ascii")
        subprocess.run(
            [sys.executable, "-m", "ziglang", "cc", "-target", "thumb-freestanding-eabi",
             "-mcpu=cortex_a9", "-c", str(s_file), "-o", str(o_file)],
            check=True, capture_output=True,
        )
        with open(o_file, "rb") as f:
            ef = ELFFile(f)
            text = bytearray(ef.get_section_by_name(".text").data())
            symtab = ef.get_section_by_name(".symtab")
            syms = {s.name: (s["st_value"] & ~1) for s in symtab.iter_symbols()}

    patches = [
        ("_p_bl_lookup", FN_LOOKUP_DESC, True),
        ("_p_bl_load_base", FN_LOAD_DDX, True),
        ("_p_bw_resume_base", RESUME, False),
        ("_p_bl_load_fast", FN_LOAD_DDX, True),
        ("_p_bw_resume_fast", RESUME, False),
    ]
    for name, target, is_bl in patches:
        off = syms[name]
        assert text[off:off + 4] == b"\xaf\xf3\x00\x80", f"unexpected nop.w at {name}: {text[off:off+4].hex()}"
        text[off:off + 4] = enc_thumb_bw(CAVE + off, target, link=is_bl)

    while len(text) % 4:
        text.extend(b"\x00\xbf")
    assert len(text) <= CAVE_MAX, f"cave too large: {len(text)} > {CAVE_MAX}"
    assert CAVE + len(text) <= TEXT_END, f"cave crosses {TEXT_END:#x}"
    return bytes(text)


CAVE_BYTES = assemble_cave()
COMMIT_WORD = enc_thumb_bw(LIVE, CAVE, link=False)
CAVE_WORDS = [(CAVE + i, CAVE_BYTES[i:i + 4]) for i in range(0, len(CAVE_BYTES), 4)]


def pack_ddx_list(pixels):
    """Build a sorted DDX word array terminated with Sony's 0x3ffeffe0 sentinel."""
    grouped = {}
    for x, y in pixels:
        key = (y, x >> 2)
        grouped[key] = grouped.get(key, 0) | (1 << (x & 3))
    words = []
    for (y, x4), mask in sorted(grouped.items()):
        words.append(((y & 0x3FFF) << 16) | ((x4 & 0xFFF) << 4) | (mask & 0xF))
    words.append(0x3FFEFFE0)
    return struct.pack(f"<{len(words)}I", *words)


def unpack_ddx_sram(raw, x_off=0, y_off=0):
    """Decode DDX words back into full-sensor (x, y) coordinates given HW origin (x_off, y_off)."""
    pts = []
    for i in range(0, len(raw), 4):
        w = struct.unpack_from("<I", raw, i)[0]
        if w == 0 or w == 0x3FFEFFE0:
            break
        y = (w >> 16) & 0x3FFF
        x4 = (w >> 4) & 0xFFF
        for b in range(4):
            if w & (1 << b):
                pts.append(((x4 << 2) + b + x_off, y + y_off))
    return pts


def build_backup_table(mu, tbl_va, pool_va, entries):
    """Populate a Sony defect table (0x17bdca4 or 0x17bfd94) with exact firmware layout."""
    mu.mem_write(tbl_va, b"\x00" * 0x20F0)
    mu.mem_write(tbl_va + 0x08, struct.pack("<I", pool_va))
    mu.mem_write(tbl_va + 0x10, struct.pack("<I", len(entries)))
    mu.mem_write(tbl_va + 0x14, struct.pack("<I", len(entries)))
    mu.mem_write(tbl_va + 0x20E8, struct.pack("<I", 0))
    cur_off = 0
    for idx, (img5, attr12, ddx) in enumerate(entries):
        assert len(img5) == 5 and len(attr12) == 12 and len(ddx) % 4 == 0
        mu.mem_write(tbl_va + 0x18 + idx * 8, img5 + b"\x00" + struct.pack("<H", idx))
        mu.mem_write(tbl_va + 0x978 + idx * 8, struct.pack("<II", cur_off, len(ddx)))
        mu.mem_write(tbl_va + 0x12D8 + idx * 12, attr12)
        mu.mem_write(pool_va + cur_off, ddx)
        cur_off += len(ddx)


def run_end_to_end(cp_bytes, patched, mode, rect_h, split_ch,
                   include_base_factory=True, include_base_user=True,
                   flip_h=0, flip_v=0, ddx_disabled=False):
    """Run real cpapp-b.bin from 0x8c45b0 through 0x8c45e0 -> (cave) -> 0x8c3ad8 -> 0x8c45ec."""
    fw = bytearray(cp_bytes)
    if patched:
        fw[CAVE - BASE:CAVE - BASE + len(CAVE_BYTES)] = CAVE_BYTES
        fw[LIVE - BASE:LIVE - BASE + 4] = COMMIT_WORD

    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    fw_start = BASE & ~0xFFF
    ro_split = TEXT_END
    fw_end = (BASE + len(fw) + 0xFFF) & ~0xFFF
    # Enforce XN=0 strictly below 0xc13000 and UC_PROT_READ ONLY on .rodata >= 0xc13000
    mu.mem_map(fw_start, ro_split - fw_start, UC_PROT_READ | UC_PROT_EXEC)
    mu.mem_map(ro_split, fw_end - ro_split, UC_PROT_READ)
    mu.mem_write(BASE, bytes(fw))

    for base, sz in (
        (0x017B0000, 0x20000),  # 0x17bd984, 0x17bdca4, 0x17bfd94
        (0x019F0000, 0x10000),  # 0x19f5a5c
        (0x01A40000, 0x10000),  # 0x1a4df24
        (0x01FC0000, 0x10000),  # 0x1fc7bd0
        (0x20000000, 0x80000),  # stack, scratch, DDX pools
        (0xF3500000, 0x800000), # fake HW register blocks (0xf3510000 = HWID 1, 0xf3c10000 = HWID 2)
        (0xFF000000, 0x100000), # DDX SRAM (HWID 0: 0xff080000, HWID 1: 0xff0b0000, HWID 2: 0xff000000)
    ):
        mu.mem_map(base, sz, UC_PROT_READ | UC_PROT_WRITE)

    mu.mem_write(ENABLE_FLAG, struct.pack("<I", 0 if ddx_disabled else 1))
    mu.mem_write(DISABLE_BYTE, b"\x00")
    mu.mem_write(GEN_BYTE, b"\x07")
    mu.mem_write(SENS_CFG_BYTE, b"\x01\x02")

    # Full-sensor 5952x3968 ground-truth hot pixels across top band (0..405), center (406..3753), bottom (3754..3967)
    # on Left-only (x<2600), overlap (2600..3351), and Right-only (x>=3352).
    factory_pixels = [
        (500, 250),    # top band, Left (inside 214..405 open-gate extension, outside stock 406..3753)
        (4800, 260),   # top band, Right
        (1200, 2000),  # center, Left
        (2900, 2000),  # center, overlap (both Left & Right!)
        (4500, 2000),  # center, Right
        (700, 3850),   # bottom band, Left
        (5100, 3850),  # bottom band, Right
    ]
    user_pixels = [
        (900, 300),    # top band, Left
        (1600, 2200),  # center, Left
        (4100, 2200),  # center, Right
        (4300, 3880),  # bottom band, Right
    ]

    def crop_slice(pxs, x0, y0, w, h):
        return [(x - x0, y - y0) for (x, y) in pxs if x0 <= x < x0 + w and y0 <= y < y0 + h]

    flip_bits = ((flip_v & 1) << 5) | ((flip_h & 1) << 6)
    attr_flip = ((flip_v & 1) << 2) | ((flip_h & 1) << 3)

    def make_entries(pxs, include_base):
        ents = []
        for dm in (0x08C0, 0x0820, 0x0880, 0x0830):
            h_stock = 3156 if (dm & ~0x2010) == 0x0820 and (dm & 0x10) else 3348
            w_total = 5612 if (dm & 0x10) else 5952
            w_l = 2976 if (dm & 0x10) else 3352
            x_r = 2636 if (dm & 0x10) else 2600
            w_r = w_total - x_r
            ents.append((
                struct.pack("<IB", dm, 1 | flip_bits),
                struct.pack("<BBHHHHBB", attr_flip, 0, 0, 406, w_l, h_stock, 1, 0),
                pack_ddx_list(crop_slice(pxs, 0, 406, w_l, h_stock)),
            ))
            ents.append((
                struct.pack("<IB", dm, 2 | flip_bits | 0x10),
                struct.pack("<BBHHHHBB", attr_flip, 0, x_r, 406, w_r, h_stock, 1, 0),
                pack_ddx_list(crop_slice(pxs, x_r, 406, w_r, h_stock)),
            ))
        ents.append((
            struct.pack("<IB", 0xE010, 1 | flip_bits),
            struct.pack("<BBHHHHBB", attr_flip, 0, 0, 0, 3352, 3968, 1, 0),
            pack_ddx_list(crop_slice(pxs, 0, 0, 3352, 3968)),
        ))
        if include_base:
            ents.append((
                struct.pack("<IB", 0x8000, 0x10 | flip_bits),
                struct.pack("<BBHHHHBB", attr_flip | 0x02, 0, 0, 0, 0, 0, 1, 0),
                pack_ddx_list(pxs),
            ))
        return ents

    build_backup_table(mu, TBL_FACTORY, 0x20040000, make_entries(factory_pixels, include_base_factory))
    build_backup_table(mu, TBL_USER, 0x20050000, make_entries(user_pixels, include_base_user))

    CTX = 0x20020000
    HW = 0x20020100
    SB = 0x20020200
    mu.mem_write(CTX, struct.pack("<I", 0xFFFF) + b"\x00" * 0x3C)
    # HW+4 selects HWID in 0x77a87c: 0xf3510000 -> HWID 1 (Left), 0xf3c10000 -> HWID 2 (Right)
    hw_reg_base = 0xF3510000 if split_ch == 1 else 0xF3C10000
    mu.mem_write(HW + 4, struct.pack("<I", hw_reg_base))
    mu.mem_write(SB, struct.pack("<IIII", 1, 0, 1, 0))

    RET_SENTINEL = 0x2001FFF0
    SP = 0x2001FE00
    DESC = SP + 0x18
    RECT = SP + 0x0C
    IMG5 = 0x20020300

    mu.mem_write(SP, b"\x00" * 0x80)
    saved = [0x11111111, 0x22222222, 0x33333333, 0x44444444,
             0x55555555, 0x66666666, 0x77777777, 0x88888888,
             RET_SENTINEL | 1]
    mu.mem_write(SP + 0x3C, struct.pack("<9I", *saved))

    is_50p = (mode & ~0x2000) == 0x0830
    if mode == 0xE010:
        rect_x, rect_w, rect_y = 0, 3352, 0
    else:
        if split_ch == 1:
            rect_x, rect_w = 0, (2976 if is_50p else 3352)
        else:
            rect_x, rect_w = (2636, 2976) if is_50p else (2600, 3352)
        rect_y = 406 if rect_h in (3348, 3156) else (214 if rect_h in (3876, 3732) else 94)

    mu.mem_write(RECT, struct.pack("<HHii", rect_h, rect_w, rect_y, rect_x))
    hwid_bit = 0x10 if split_ch == 2 else 0x00
    mu.mem_write(IMG5, struct.pack("<IB", mode, split_ch | hwid_bit | flip_bits))

    trace = {
        "fast_dma_called": False,
        "mismatch_called": False,
        "hw_origin": None,
        "dma_lists": [],
        "sram_lens": [],
        "cave_entered": False,
        "lookup_calls": 0,
    }

    STUBS = {
        0x5DE164: "twai_flg",
        0x5DD46C: "set_flg",
        0x5DD8FC: "clr_flg",
        0x522378: "tail_set_flg",
        0x264230: "dma_stop",
        0x35C418: "log_start",
        0x77A8E0: "set_hw_origin",
        0x8C305E: "log_fast",
        0x2684C0: "fast_dma330",
        0x8C3140: "log_mismatch",
        0x77A898: "commit_sram",
        0x8C3168: "log_done",
        0x77A8C6: "hw_enable",
        0xB287B4: "printf",
        0x8C37F0: "get_ctx",
    }

    def hook_code(uc, addr, size, _):
        if addr == CAVE:
            trace["cave_entered"] = True
        if addr == FN_LOOKUP_DESC:
            trace["lookup_calls"] += 1
        if addr == 0x8C45CE:
            # Skip 0x8c460c (RECT is already populated); advance to 0x8c45d2
            uc.reg_write(R.UC_ARM_REG_PC, 0x8C45D2 | 1)
            return
        if addr == 0x8C37F0:
            uc.reg_write(R.UC_ARM_REG_R0, CTX)
            uc.reg_write(R.UC_ARM_REG_PC, uc.reg_read(R.UC_ARM_REG_LR))
            return
        if addr in STUBS:
            name = STUBS[addr]
            if name == "twai_flg":
                uc.reg_write(R.UC_ARM_REG_R0, 0)
            elif name == "set_hw_origin":
                trace["hw_origin"] = (uc.reg_read(R.UC_ARM_REG_R2) << 2, uc.reg_read(R.UC_ARM_REG_R1))
            elif name == "fast_dma330":
                trace["fast_dma_called"] = True
                p_arr = uc.reg_read(R.UC_ARM_REG_R1)
                l_arr = uc.reg_read(R.UC_ARM_REG_R2)
                for k in range(2):
                    ptr = struct.unpack("<I", uc.mem_read(p_arr + k * 4, 4))[0]
                    ln = struct.unpack("<I", uc.mem_read(l_arr + k * 4, 4))[0]
                    if ln > 0:
                        trace["dma_lists"].append(bytes(uc.mem_read(ptr, ln)))
            elif name == "commit_sram":
                trace["mismatch_called"] = True
                lens = struct.unpack("<II", uc.mem_read(uc.reg_read(R.UC_ARM_REG_R2), 8))
                offs = struct.unpack("<II", uc.mem_read(uc.reg_read(R.UC_ARM_REG_R1), 8))
                trace["sram_lens"] = list(lens)
                trace["sram_offs"] = list(offs)
            uc.reg_write(R.UC_ARM_REG_PC, uc.reg_read(R.UC_ARM_REG_LR))

    mu.hook_add(UC_HOOK_CODE, hook_code)

    mu.reg_write(R.UC_ARM_REG_SP, SP)
    mu.reg_write(R.UC_ARM_REG_R0, DESC)
    mu.reg_write(R.UC_ARM_REG_R1, IMG5)
    mu.reg_write(R.UC_ARM_REG_R2, SB)
    mu.reg_write(R.UC_ARM_REG_R5, RECT)
    mu.reg_write(R.UC_ARM_REG_R6, IMG5)
    mu.reg_write(R.UC_ARM_REG_R7, SP + 0x58)
    mu.reg_write(R.UC_ARM_REG_R8, HW)
    mu.reg_write(R.UC_ARM_REG_R9, SB)
    mu.reg_write(R.UC_ARM_REG_R11, DESC)

    mu.emu_start(0x8C45B4 | 1, RET_SENTINEL, count=500000)

    assert mu.reg_read(R.UC_ARM_REG_SP) == SP + 0x60, f"SP mismatch: {mu.reg_read(R.UC_ARM_REG_SP):#x}"
    assert mu.reg_read(R.UC_ARM_REG_R4) == 0x55555555
    assert mu.reg_read(R.UC_ARM_REG_R5) == 0x66666666
    assert mu.reg_read(R.UC_ARM_REG_R6) == 0x77777777
    assert mu.reg_read(R.UC_ARM_REG_R7) == 0x88888888
    assert mu.reg_read(R.UC_ARM_REG_R8) == 0x11111111
    assert mu.reg_read(R.UC_ARM_REG_R9) == 0x22222222
    assert mu.reg_read(R.UC_ARM_REG_R10) == 0x33333333
    assert mu.reg_read(R.UC_ARM_REG_R11) == 0x44444444

    corrected = []
    if trace["fast_dma_called"]:
        assert trace["hw_origin"] == (0, 0)
        for buf in trace["dma_lists"]:
            corrected.extend(unpack_ddx_sram(buf, rect_x, rect_y))
    elif trace["mismatch_called"]:
        assert trace["hw_origin"] == (rect_x, rect_y)
        sram_base = 0xFF0B0000 if split_ch == 1 else 0xFF000000
        hw_base_off = 0x30000 if split_ch == 1 else 0
        for off, ln in zip(trace["sram_offs"], trace["sram_lens"]):
            if ln > 0:
                raw = bytes(mu.mem_read(sram_base + (off - hw_base_off), ln))
                corrected.extend(unpack_ddx_sram(raw, 0, 0))

    expected_all = [
        (x, y) for (x, y) in (factory_pixels + user_pixels)
        if rect_x <= x < rect_x + rect_w and rect_y <= y < rect_y + rect_h
    ]
    return trace, sorted(set(corrected)), sorted(set(expected_all))


def run_all_tests(cp_bytes):
    assert hashlib.sha256(cp_bytes).hexdigest() == CP_SHA256
    assert cp_bytes[LIVE - BASE:LIVE - BASE + 4] == b"\x2b\x46\xff\xf7"
    assert not any(cp_bytes[CAVE - BASE:CAVE - BASE + CAVE_MAX])
    assert CAVE + len(CAVE_BYTES) <= TEXT_END

    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    insns = list(md.disasm(CAVE_BYTES, CAVE))
    assert insns[0].mnemonic == "mov" and insns[0].op_str == "r3, r5"

    results = []
    # 1. Stock 4K modes (0x08c0/0x0820/0x0880 h=3348, 0x0830 h=3156) -> fast DMA, 1 lookup only
    for dm, h in ((0x08C0, 3348), (0x0820, 3348), (0x0880, 3348), (0x0830, 3156)):
        for ch in (1, 2):
            tr, got, exp = run_end_to_end(cp_bytes, True, dm, h, ch)
            assert tr["cave_entered"] and tr["fast_dma_called"] and not tr["mismatch_called"]
            assert tr["lookup_calls"] == 1
            assert got == exp, f"stock {dm:#x} ch={ch}: got {got} != exp {exp}"
            results.append(f"stock {dm:#x} h={h} ch={ch}: fast-DMA exact ({len(got)}/{len(exp)})")

    # 2. Unpatched Open Gate (0x08c0, h=3876) -> reproduces the exact bug
    tr_l, got_l, exp_l = run_end_to_end(cp_bytes, False, 0x08C0, 3876, 1)
    tr_r, got_r, exp_r = run_end_to_end(cp_bytes, False, 0x08C0, 3876, 2)
    assert tr_l["mismatch_called"] and got_l != exp_l
    assert tr_r["mismatch_called"] and got_r != exp_r
    results.append(f"unpatched OG 0x08c0: L/R corrupted ({len(got_l)}/{len(exp_l)}, {len(got_r)}/{len(exp_r)})")

    # 3. Patched Open Gate (0x08c0, 0x0820, 0x0880 @ 3876 & 3968; 0x0830 @ 3732)
    for dm, hs in ((0x08C0, (3876, 3968)), (0x0820, (3876, 3968)), (0x0880, (3876,)), (0x0830, (3732,))):
        for h in hs:
            for ch in (1, 2):
                for fh, fv in ((0, 0), (1, 1)):
                    tr, got, exp = run_end_to_end(cp_bytes, True, dm, h, ch, flip_h=fh, flip_v=fv)
                    assert tr["cave_entered"] and tr["mismatch_called"] and not tr["fast_dma_called"]
                    assert tr["lookup_calls"] == 2
                    assert got == exp, f"patched OG {dm:#x} h={h} ch={ch} f=({fh},{fv}): {got} != {exp}"
                results.append(f"patched OG {dm:#x} h={h} ch={ch}: exact ({len(got)}/{len(exp)} pixels)")

    # 4. Factory-only BASE (user never ran Pixel Mapping)
    tr, got, _ = run_end_to_end(cp_bytes, True, 0x08C0, 3876, 2, include_base_factory=True, include_base_user=False)
    assert tr["mismatch_called"] and len(got) == 4
    results.append(f"patched OG factory-only BASE ch=2: exact ({len(got)}/4 factory pixels)")

    # 5. Fail-safe: neither table has 0x8000 BASE -> graceful fallback
    tr, got, _ = run_end_to_end(cp_bytes, True, 0x08C0, 3876, 1, include_base_factory=False, include_base_user=False)
    assert tr["cave_entered"] and tr["lookup_calls"] == 2 and tr["mismatch_called"]
    results.append("patched OG missing-BASE fail-safe: graceful fallback OK")

    # 6. Non-open-gate full-height still mode (0xe010, h=3968) -> untouched fast path (1 lookup!)
    tr, got, exp = run_end_to_end(cp_bytes, True, 0xE010, 3968, 1)
    assert tr["cave_entered"] and tr["fast_dma_called"] and tr["lookup_calls"] == 1 and got == exp
    results.append(f"stock still 0xe010 h=3968: untouched fast-DMA ({len(got)}/{len(exp)})")

    # 7. Defect correction disabled globally -> untouched, 1 lookup, 0 loads
    tr, got, _ = run_end_to_end(cp_bytes, True, 0x08C0, 3876, 1, ddx_disabled=True)
    assert tr["cave_entered"] and tr["lookup_calls"] == 1 and not tr["fast_dma_called"] and not tr["mismatch_called"]
    results.append("DDX globally disabled: untouched (1 lookup, 0 loads)")

    return results, insns


if __name__ == "__main__":
    cp = find_cpapp(sys.argv[1] if len(sys.argv) > 1 else None).read_bytes()
    res, insns = run_all_tests(cp)
    print(f"CAVE @ {CAVE:#x}..{CAVE + len(CAVE_BYTES):#x} ({len(CAVE_BYTES)} B, {len(CAVE_WORDS)} words < {TEXT_END:#x}), COMMIT @ {LIVE:#x}: {COMMIT_WORD.hex()}")
    for i in insns:
        print(f"  {i.address:#08x}: {i.mnemonic:8s} {i.op_str}")
    print("--- EMULATION RESULTS ---")
    for line in res:
        print("  PASS:", line)
    print(f"ALL {len(res)} CASES PASSED.")
