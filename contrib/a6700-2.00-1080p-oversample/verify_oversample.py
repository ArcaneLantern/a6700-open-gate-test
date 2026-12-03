#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline verifier for ILCE-6700 (A6700) 2.00 1080p 6K-oversampling patch (L41/L42).

Runs strictly offline (zero USB, zero flash, zero network):
1. Verifies fhd60_oversample_a6700_200.json against unmodified cpapp-b.bin (SHA-256,
   patch sites, sensor-window & code-anchor guards, DriveModeArr/readout tables,
   and full Capstone Thumb-2 round-trip disassembly of RecGetMode & LiveGetMode).
2. Emulates RecGetMode & LiveGetMode branches in Unicorn ARM32 Thumb on real
   unmodified and patched cpapp-b.bin bytes.
3. Emulates the compiled AArch64 ELF helpers (libJit_a6700_L41.so and
   libJit_a6700_L42.so) in Unicorn ARM64 across apply, idempotent re-run,
   putback, stock sensor-window guard (L5 & T5), code-anchor guard, mixed/foreign
   bytes, DMA write/readback failures + rollback, undo-incomplete, and O_EXCL,
   checking a6700_run.py & ct6_level1_run.py readcheck_result.txt contracts.
4. Verifies byte-for-byte build reproducibility across two isolated build.sh runs.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_THUMB, Cs
from unicorn import (
    UC_ARCH_ARM,
    UC_ARCH_ARM64,
    UC_HOOK_CODE,
    UC_HOOK_INTR,
    UC_MODE_ARM,
    UC_MODE_THUMB,
    Uc,
    arm64_const as A64,
    arm_const as A32,
)

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
CP_BASE = 0x108000
EXPECTED_CP_SHA256 = "61b7fe5c0ce227ea865d799b81fe77ae359b7c5dcd39d13c9c2241d9cad23559"

REC_START, REC_END = 0x004B4434, 0x004B4670
LIVE_START, LIVE_END = 0x00B0D84A, 0x00B0D9BA
IMAGER_FN = 0x0096E94A
MODE_CHECK_FN = 0x0096EA8A
FATAL_LOG_FN = 0x00B287B4
IMAGER_OBJ = 0x017FAB08

# AArch64 ELF / syscall / stub constants
ELF_BASE = 0x40000000
STUB_BASE = 0x41000000
STACK_BASE = 0x42000000
STACK_SIZE = 0x20000
DMM_PHYS_BASE = 0x440000000
DMM_BUF_PAGES = 4
RESULT_PATH = "/tmp_wbshd/readcheck_result.txt"
DEV_MEM = "/dev/mem"

# ARM64 Linux syscalls
SC_OPENAT = 56
SC_CLOSE = 57
SC_WRITE = 64
SC_GETEUID = 175
SC_MUNMAP = 215
SC_MMAP = 222

# ELF dynamic tags & relocation types
DT_NEEDED = 1
DT_PLTRELSZ = 2
DT_STRTAB = 5
DT_SYMTAB = 6
DT_RELA = 7
DT_RELASZ = 8
DT_RELAENT = 9
DT_SONAME = 14
DT_JMPREL = 23
DT_INIT_ARRAY = 25
DT_INIT_ARRAYSZ = 27
R_AARCH64_RELATIVE = 1027
R_AARCH64_GLOB_DAT = 1025
R_AARCH64_JUMP_SLOT = 1026


def find_cpapp(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_file():
            raise FileNotFoundError(f"cpapp-b.bin not found at {p}")
        return p
    env_dir = os.environ.get("SONY_FW_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / "cpapp-b.bin")
    candidates.extend([
        REPO_ROOT.parent / "firmwares" / "a6700" / "ghidra_targets" / "cpapp-b.bin",
        REPO_ROOT / "work" / "extracted" / "a6700_200" / "0700_part_image" / "dev" / "nflasha8" / "cpapp-b.bin",
    ])
    for c in candidates:
        if c.is_file():
            return c
    return None


def verify_firmware_and_design(cp_bytes: bytes, design: dict) -> None:
    sha = hashlib.sha256(cp_bytes).hexdigest()
    assert sha == design["artifact_sha256"]["cpapp-b.bin"] == EXPECTED_CP_SHA256, f"SHA mismatch: {sha}"

    for p in design["patches"]:
        ram = int(p["ram_address"], 16)
        foff = int(p["file_off"], 16)
        assert ram - CP_BASE == foff
        old = bytes.fromhex(p["old"])
        new = bytes.fromhex(p["new"])
        assert len(old) == len(new) == p["length"] == 4
        assert cp_bytes[foff : foff + 4] == old, f"stock mismatch at {p['ram_address']}"

    for g in design["guards"]:
        ram = int(g["ram_address"], 16)
        foff = int(g["file_off"], 16)
        assert ram - CP_BASE == foff
        gb = bytes.fromhex(g["bytes"])
        assert cp_bytes[foff : foff + len(gb)] == gb, f"guard mismatch at {g['ram_address']}"

    # Verify DriveModeArr (0x00dc7b5c), column_map (0x010ce250), and readout tables
    mode_ids = struct.unpack_from("<31I", cp_bytes, 0x00DC7B5C - CP_BASE)
    col_map = struct.unpack_from("<31I", cp_bytes, 0x010CE250 - CP_BASE)
    i_0b20 = mode_ids.index(0x0B20)
    i_0820 = mode_ids.index(0x0820)
    assert col_map[i_0b20] == 4, f"0x0B20 col={col_map[i_0b20]}"
    assert col_map[i_0820] == 1, f"0x0820 col={col_map[i_0820]}"

    s0_0b20 = struct.unpack_from("<19H", cp_bytes, 0x00EB4CC2 - CP_BASE + i_0b20 * 38)
    s0_0820 = struct.unpack_from("<19H", cp_bytes, 0x00EB4CC2 - CP_BASE + i_0820 * 38)
    assert (s0_0b20[4], s0_0b20[13]) == (1984, 1116), f"0x0B20 stream0={s0_0b20}"
    assert (s0_0820[4], s0_0820[13]) == (5952, 3348), f"0x0820 stream0={s0_0820}"

    # Capstone Thumb-2 round-trip disassembly of RecGetMode and LiveGetMode
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    patched = bytearray(cp_bytes)
    for p in design["patches"]:
        foff = int(p["file_off"], 16)
        patched[foff : foff + 4] = bytes.fromhex(p["new"])

    patch_addrs = {int(p["ram_address"], 16) for p in design["patches"]}

    def check_fn(start: int, end: int, name: str, expected_diffs: int) -> int:
        # Note RecGetMode has inline 4-byte TBB data tables at 0x4b44c2..0x4b44c6 and 0x4b455c..0x4b4560
        stock_insns = list(md.disasm(cp_bytes[start - CP_BASE : end - CP_BASE], start))
        patch_insns = list(md.disasm(bytes(patched[start - CP_BASE : end - CP_BASE]), start))
        assert len(stock_insns) == len(patch_insns), f"{name}: insn count changed"
        diffs = []
        for s_i, p_i in zip(stock_insns, patch_insns):
            if s_i.bytes != p_i.bytes:
                assert s_i.address == p_i.address
                assert s_i.address in patch_addrs, f"{name}: unexpected diff at 0x{s_i.address:08x}"
                assert s_i.size == p_i.size == 4
                assert s_i.mnemonic == p_i.mnemonic == "mov.w"
                assert "#0xb20" in s_i.op_str and "#0x820" in p_i.op_str
                diffs.append((s_i.address, f"{s_i.mnemonic} {s_i.op_str}", f"{p_i.mnemonic} {p_i.op_str}"))
        assert len(diffs) == expected_diffs, f"{name}: expected {expected_diffs} diffs, got {len(diffs)}"
        return len(stock_insns)

    n_rec = check_fn(REC_START, REC_END, "RecGetMode", 2)
    n_live = check_fn(LIVE_START, LIVE_END, "LiveGetMode", 2)
    print(f"[PASS] Firmware & design checks: SHA-256 OK, 4 sites + 7 guards OK, "
          f"0x0B20(Col 4 1984x1116) -> 0x0820(Col 1 5952x3348), "
          f"Thumb-2 round-trip OK ({n_rec} RecGetMode + {n_live} LiveGetMode insns, 2+2 diffs)")


def run_thumb_branch(cp_bytes: bytes, fn_addr: int, r0: int, r1: int, r2: int, r3: int,
                     allowed_modes: set[int]) -> tuple[int, list[int], list[tuple[int, int]]]:
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    uc.mem_map(0x100000, 0x1200000)
    uc.mem_write(CP_BASE, cp_bytes)
    uc.mem_map(0x20000000, 0x10000)
    sp = 0x20008000
    uc.mem_write(sp, struct.pack("<I", 0))
    ret_addr = 0x2000FF00

    uc.reg_write(A32.UC_ARM_REG_SP, sp)
    uc.reg_write(A32.UC_ARM_REG_LR, ret_addr | 1)
    uc.reg_write(A32.UC_ARM_REG_R0, r0)
    uc.reg_write(A32.UC_ARM_REG_R1, r1)
    uc.reg_write(A32.UC_ARM_REG_R2, r2)
    uc.reg_write(A32.UC_ARM_REG_R3, r3)

    checked: list[int] = []
    fatals: list[tuple[int, int]] = []

    def hook(emu, addr, size, user_data):
        if addr == IMAGER_FN:
            emu.reg_write(A32.UC_ARM_REG_R0, IMAGER_OBJ)
            emu.reg_write(A32.UC_ARM_REG_PC, emu.reg_read(A32.UC_ARM_REG_LR))
        elif addr == MODE_CHECK_FN:
            mode = emu.reg_read(A32.UC_ARM_REG_R1)
            checked.append(mode)
            emu.reg_write(A32.UC_ARM_REG_R0, 1 if mode in allowed_modes else 0)
            emu.reg_write(A32.UC_ARM_REG_PC, emu.reg_read(A32.UC_ARM_REG_LR))
        elif addr == FATAL_LOG_FN:
            fatals.append((emu.reg_read(A32.UC_ARM_REG_R2), emu.reg_read(A32.UC_ARM_REG_R3)))
            emu.reg_write(A32.UC_ARM_REG_R0, 0)
            emu.reg_write(A32.UC_ARM_REG_PC, emu.reg_read(A32.UC_ARM_REG_LR))

    uc.hook_add(UC_HOOK_CODE, hook)
    uc.emu_start(fn_addr | 1, ret_addr, count=2000)
    return uc.reg_read(A32.UC_ARM_REG_R0), checked, fatals


def verify_thumb_emulation(cp_bytes: bytes, design: dict) -> None:
    patched = bytearray(cp_bytes)
    for p in design["patches"]:
        foff = int(p["file_off"], 16)
        patched[foff : foff + 4] = bytes.fromhex(p["new"])
    patched_bytes = bytes(patched)

    # Stock DriveModeArr modes supported at 59.94p/50p (no 0x0b80 in DriveModeArr)
    high_fps_modes = {0x0520, 0x0820, 0x0B20, 0x2820, 0x0521, 0x0821, 0x0B21}
    low_fps_modes = high_fps_modes | {0x0580, 0x0880, 0x0B80, 0x2880}

    cases = [
        # (label, fn, args, allowed, expected_stock, expected_patched)
        ("LiveGetMode 1080p59.94/50p", LIVE_START, (0, 4, 0, 0), high_fps_modes, 0x0B20, 0x0820),
        ("LiveGetMode 1080p59.94/50p r3=2", LIVE_START, (0, 4, 0, 2), high_fps_modes, 0x0B20, 0x0820),
        ("LiveGetMode 4K59.94/50p", LIVE_START, (0, 3, 0, 0), high_fps_modes, 0x0820, 0x0820),
        ("LiveGetMode 4K59.94/50p r3=2 crop", LIVE_START, (0, 3, 0, 2), high_fps_modes, 0x2820, 0x2820),
        ("LiveGetMode 24/25/30p r1=2", LIVE_START, (0, 2, 0, 0), high_fps_modes, 0x0520, 0x0520),
        ("RecGetMode 1080p59.94/50p (0x0b80 rejected)", REC_START, (0, 4, 0, 0), high_fps_modes, 0x0B20, 0x0820),
        ("RecGetMode 1080p (0x0b80 available)", REC_START, (0, 4, 0, 0), low_fps_modes, 0x0B80, 0x0B80),
        ("RecGetMode 4K59.94/50p (0x0880 rejected)", REC_START, (0, 3, 0, 0), high_fps_modes, 0x0820, 0x0820),
        ("RecGetMode 4K24/25/30p (0x0880 available)", REC_START, (0, 3, 0, 0), low_fps_modes, 0x0880, 0x0880),
        ("RecGetMode 4K59.94/50p r3=2 crop", REC_START, (0, 3, 0, 2), high_fps_modes, 0x2820, 0x2820),
    ]
    for label, fn, args, allowed, exp_s, exp_p in cases:
        s_ret, _, s_fat = run_thumb_branch(cp_bytes, fn, *args, allowed)
        p_ret, _, p_fat = run_thumb_branch(patched_bytes, fn, *args, allowed)
        assert not s_fat and not p_fat, f"{label}: unexpected fatal log"
        assert s_ret == exp_s, f"{label}: stock got 0x{s_ret:04x}, expected 0x{exp_s:04x}"
        assert p_ret == exp_p, f"{label}: patched got 0x{p_ret:04x}, expected 0x{exp_p:04x}"
    print(f"[PASS] ARM32 Thumb Unicorn branch checks: {len(cases)}/{len(cases)} cases passed")


def parse_a64_elf(so_bytes: bytes) -> dict:
    assert so_bytes[:4] == b"\x7fELF" and so_bytes[4] == 2 and so_bytes[5] == 1
    e_machine = struct.unpack_from("<H", so_bytes, 18)[0]
    assert e_machine == 183, f"expected EM_AARCH64 (183), got {e_machine}"
    e_phoff = struct.unpack_from("<Q", so_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", so_bytes, 54)

    loads = []
    dyn_off = dyn_size = 0
    for i in range(e_phnum):
        p_type, p_flags, p_off, p_vaddr, _, p_filesz, p_memsz, _ = struct.unpack_from(
            "<IIQQQQQQ", so_bytes, e_phoff + i * e_phentsize
        )
        if p_type == 1:
            loads.append((p_vaddr, p_off, p_filesz, p_memsz, p_flags))
        elif p_type == 2:
            dyn_off, dyn_size = p_off, p_filesz

    dyn = {}
    needed = []
    for off in range(dyn_off, dyn_off + dyn_size, 16):
        tag, val = struct.unpack_from("<qQ", so_bytes, off)
        if tag == 0:
            break
        if tag == DT_NEEDED:
            needed.append(val)
        else:
            dyn[tag] = val

    def vaddr_to_off(va: int) -> int:
        for lv, lo, lfsz, _, _ in loads:
            if lv <= va < lv + lfsz:
                return lo + (va - lv)
        raise ValueError(f"vaddr 0x{va:x} not in file")

    strtab_off = vaddr_to_off(dyn[DT_STRTAB])
    symtab_off = vaddr_to_off(dyn[DT_SYMTAB])

    def cstr(str_off: int) -> str:
        s = strtab_off + str_off
        e = so_bytes.index(0, s)
        return so_bytes[s:e].decode("ascii")

    needed_names = [cstr(x) for x in needed]
    soname = cstr(dyn[DT_SONAME]) if DT_SONAME in dyn else ""
    assert soname == "libJit.so", f"unexpected SONAME: {soname!r}"
    assert needed_names == ["libsencore.so"], f"unexpected NEEDED: {needed_names}"

    relas = []
    for tag_ptr, tag_sz in ((DT_RELA, DT_RELASZ), (DT_JMPREL, DT_PLTRELSZ)):
        if tag_ptr in dyn and tag_sz in dyn:
            roff = vaddr_to_off(dyn[tag_ptr])
            rsz = dyn[tag_sz]
            for pos in range(roff, roff + rsz, 24):
                r_off, r_info, r_add = struct.unpack_from("<QQq", so_bytes, pos)
                relas.append((r_off, r_info & 0xFFFFFFFF, r_info >> 32, r_add))

    def sym_name(idx: int) -> str:
        st_name = struct.unpack_from("<I", so_bytes, symtab_off + idx * 24)[0]
        return cstr(st_name)

    init_array = []
    if DT_INIT_ARRAY in dyn and DT_INIT_ARRAYSZ in dyn:
        ia_off = vaddr_to_off(dyn[DT_INIT_ARRAY])
        ia_sz = dyn[DT_INIT_ARRAYSZ]
        for pos in range(ia_off, ia_off + ia_sz, 8):
            init_array.append(struct.unpack_from("<Q", so_bytes, pos)[0])

    return {
        "loads": loads,
        "relas": relas,
        "sym_name": sym_name,
        "init_array": init_array,
    }


def check_readcheck_contract(data: bytes, level: int) -> dict:
    """Validate against both ct6_level1_run.py and a6700_run.py write_result()."""
    text = data.decode("utf-8", "replace")
    lines = text.split("\n")
    head_re = re.match(rb"readcheck 1 level %d\neuid (\d+)\n" % level, data)
    done_re = re.search(rb"== done, bytes written before this line: (\d+)\n\Z", data)
    assert head_re, f"bad header for level {level}: {lines[:2]!r}"
    assert done_re, f"missing/malformed footer: {lines[-3:]!r}"
    assert int(done_re.group(1)) == done_re.start(1), "footer offset mismatch"

    pick = lambda start: next((ln for ln in lines if ln.startswith(start)), None)
    outcome = (
        "UNDO INCOMPLETE"
        if pick("!! UNDO INCOMPLETE") or pick("UNDO INCOMPLETE")
        else "DONE"
        if pick("DONE: ")
        else "NOTHING TO DO"
        if pick("NOTHING TO DO")
        else "NOT DONE"
        if pick("NOT DONE: ")
        else "UNKNOWN"
    )
    return {
        "bytes": len(data),
        "outcome": outcome,
        "problems": [ln for ln in lines if ln.startswith("!!")],
        "text": text,
    }


def run_a64_helper(
    so_bytes: bytes,
    cp_pages: dict[int, bytearray],
    *,
    existing_result: bytes | None = None,
    alloc_fail: bool = False,
    dma_fail_fn=None,
    read_corrupt_fn=None,
) -> tuple[bytes | None, dict[int, bytearray], list[tuple]]:
    info = parse_a64_elf(so_bytes)
    uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)

    # Enable FP/SIMD (CPACR_EL1.FPEN = 0b11) just in case compiled code uses Q registers
    uc.reg_write(A64.UC_ARM64_REG_CPACR_EL1, 3 << 20)

    max_va = max(v + msz for v, _, _, msz, _ in info["loads"])
    map_sz = ((max_va + 0xFFF) & ~0xFFF) + 0x2000
    uc.mem_map(ELF_BASE, map_sz)
    for vaddr, foff, filesz, _, _ in info["loads"]:
        if filesz:
            uc.mem_write(ELF_BASE + vaddr, so_bytes[foff : foff + filesz])

    # Stub page for external libsencore.so symbols & return trampoline
    uc.mem_map(STUB_BASE, 0x2000)
    ret_sentinel = STUB_BASE + 0x1000
    # Write BRK #0 at stub addresses so UC_HOOK_CODE intercepts them cleanly
    stubs = {
        "_Z9dmm_allocjPj": STUB_BASE + 0x100,
        "_Z8dmm_freej": STUB_BASE + 0x110,
        "sen_dma_transfer": STUB_BASE + 0x120,
    }
    for addr in list(stubs.values()) + [ret_sentinel]:
        uc.mem_write(addr, struct.pack("<I", 0xD4200000))  # brk #0

    # Apply relocations
    init_addrs = list(info["init_array"])
    for r_off, r_type, r_sym, r_add in info["relas"]:
        target_va = ELF_BASE + r_off
        if r_type == R_AARCH64_RELATIVE:
            val = ELF_BASE + r_add
            uc.mem_write(target_va, struct.pack("<Q", val))
            # RELATIVE relocs can also relocate .init_array entries
            if r_off in range(0, max_va):
                pass
        elif r_type in (R_AARCH64_GLOB_DAT, R_AARCH64_JUMP_SLOT):
            sname = info["sym_name"](r_sym)
            assert sname in stubs, f"unresolved external symbol: {sname}"
            uc.mem_write(target_va, struct.pack("<Q", stubs[sname]))
        else:
            raise AssertionError(f"unsupported reloc type {r_type}")

    # Re-read .init_array from relocated guest memory
    # Wait: parse_a64_elf collected unrelocated init_array entries; read from memory instead:
    relocated_inits = []
    for raw_entry in init_array_entries(so_bytes, info):
        # if RELATIVE reloc existed at that slot, memory now has ELF_BASE + addend
        relocated_inits.append(raw_entry)
    # Actually read the relocated QWORDs directly from DT_INIT_ARRAY in uc memory:
    # Let's get DT_INIT_ARRAY VA cleanly:
    init_va, init_sz = get_init_array_span(so_bytes, info["loads"])
    ctor_addrs = [
        struct.unpack("<Q", uc.mem_read(ELF_BASE + init_va + i, 8))[0]
        for i in range(0, init_sz, 8)
    ]
    assert len(ctor_addrs) == 1, f"expected 1 constructor, got {len(ctor_addrs)}"

    uc.mem_map(STACK_BASE, STACK_SIZE)
    uc.reg_write(A64.UC_ARM64_REG_SP, STACK_BASE + STACK_SIZE - 0x100)

    # Virtual DMM physical buffer (backed at VA 0x440000000 when mmap'd or mapped on demand)
    dmm_backing = bytearray(DMM_BUF_PAGES * 4096)
    dmm_mapped_va = 0x50000000
    dmm_is_mapped = False
    dmm_allocated = False

    files = {}
    if existing_result is not None:
        files[RESULT_PATH] = bytearray(existing_result)
    next_fd = 3
    open_fds: dict[int, str] = {}
    dma_log: list[tuple] = []

    def read_cstr(va: int) -> str:
        out = bytearray()
        while True:
            b = uc.mem_read(va + len(out), 1)[0]
            if b == 0:
                return out.decode("utf-8", "replace")
            out.append(b)

    def hook_intr(emu, intno, user_data):
        nonlocal next_fd, dmm_is_mapped, dmm_allocated
        pc = emu.reg_read(A64.UC_ARM64_REG_PC)
        # Unicorn triggers UC_HOOK_INTR on SVC (intno=2) or BRK (intno=7)
        if pc == ret_sentinel:
            emu.emu_stop()
            return
        if pc == stubs["_Z9dmm_allocjPj"]:
            sz = emu.reg_read(A64.UC_ARM64_REG_X0) & 0xFFFFFFFF
            h_ptr = emu.reg_read(A64.UC_ARM64_REG_X1)
            if alloc_fail or sz > DMM_BUF_PAGES * 4096:
                emu.reg_write(A64.UC_ARM64_REG_X0, 0)
            else:
                dmm_allocated = True
                emu.mem_write(h_ptr, struct.pack("<I", 0x1234))
                emu.reg_write(A64.UC_ARM64_REG_X0, DMM_PHYS_BASE)
            emu.reg_write(A64.UC_ARM64_REG_PC, emu.reg_read(A64.UC_ARM64_REG_X30))
            return
        if pc == stubs["_Z8dmm_freej"]:
            emu.reg_write(A64.UC_ARM64_REG_X0, 0)
            emu.reg_write(A64.UC_ARM64_REG_PC, emu.reg_read(A64.UC_ARM64_REG_X30))
            return
        if pc == stubs["sen_dma_transfer"]:
            direction = emu.reg_read(A64.UC_ARM64_REG_X0) & 0xFFFFFFFF
            src = emu.reg_read(A64.UC_ARM64_REG_X1)
            dst = emu.reg_read(A64.UC_ARM64_REG_X2)
            sz = emu.reg_read(A64.UC_ARM64_REG_X3) & 0xFFFFFFFF
            assert sz == 4096 and (sz & 63) == 0
            dma_log.append((direction, src, dst, sz))
            seq = len(dma_log) - 1
            if dma_fail_fn and dma_fail_fn(seq, direction, src, dst, sz):
                emu.reg_write(A64.UC_ARM64_REG_X0, 1)
                emu.reg_write(A64.UC_ARM64_REG_PC, emu.reg_read(A64.UC_ARM64_REG_X30))
                return
            if direction == 0:
                # CP -> DMM
                assert dst == DMM_PHYS_BASE
                page = bytearray(cp_pages[src])
                if read_corrupt_fn:
                    read_corrupt_fn(seq, src, page)
                if dmm_is_mapped:
                    emu.mem_write(dmm_mapped_va, bytes(page))
                else:
                    dmm_backing[:4096] = page
            elif direction == 1:
                # DMM -> CP
                assert src == DMM_PHYS_BASE
                buf = bytes(emu.mem_read(dmm_mapped_va, 4096)) if dmm_is_mapped else bytes(dmm_backing[:4096])
                cp_pages[dst][:] = buf
            else:
                raise AssertionError(f"bad DMA dir {direction}")
            emu.reg_write(A64.UC_ARM64_REG_X0, 0)
            emu.reg_write(A64.UC_ARM64_REG_PC, emu.reg_read(A64.UC_ARM64_REG_X30))
            return

        # Linux AArch64 SVC #0
        sc_num = emu.reg_read(A64.UC_ARM64_REG_X8)
        x0 = emu.reg_read(A64.UC_ARM64_REG_X0)
        x1 = emu.reg_read(A64.UC_ARM64_REG_X1)
        x2 = emu.reg_read(A64.UC_ARM64_REG_X2)
        x5 = emu.reg_read(A64.UC_ARM64_REG_X5)

        if sc_num == SC_OPENAT:
            path = read_cstr(x1)
            flags = x2
            o_excl = 0x80
            o_creat = 0x40
            if path == RESULT_PATH and (flags & o_creat) and (flags & o_excl) and path in files:
                emu.reg_write(A64.UC_ARM64_REG_X0, (-17) & 0xFFFFFFFFFFFFFFFF)  # -EEXIST
            else:
                fd = next_fd
                next_fd += 1
                open_fds[fd] = path
                if path == RESULT_PATH:
                    files[path] = bytearray()
                emu.reg_write(A64.UC_ARM64_REG_X0, fd)
        elif sc_num == SC_WRITE:
            fd = x0
            data = bytes(emu.mem_read(x1, x2))
            path = open_fds[fd]
            files[path].extend(data)
            emu.reg_write(A64.UC_ARM64_REG_X0, len(data))
        elif sc_num == SC_CLOSE:
            open_fds.pop(x0, None)
            emu.reg_write(A64.UC_ARM64_REG_X0, 0)
        elif sc_num == SC_GETEUID:
            emu.reg_write(A64.UC_ARM64_REG_X0, 0)
        elif sc_num == SC_MMAP:
            length = x1
            assert x5 == DMM_PHYS_BASE
            if not dmm_is_mapped:
                emu.mem_map(dmm_mapped_va, ((length + 0xFFF) & ~0xFFF))
                dmm_is_mapped = True
            emu.reg_write(A64.UC_ARM64_REG_X0, dmm_mapped_va)
        elif sc_num == SC_MUNMAP:
            emu.reg_write(A64.UC_ARM64_REG_X0, 0)
        else:
            raise AssertionError(f"unexpected syscall {sc_num} at 0x{pc:x}")

    uc.hook_add(UC_HOOK_INTR, hook_intr)
    uc.reg_write(A64.UC_ARM64_REG_X30, ret_sentinel)
    uc.emu_start(ctor_addrs[0], ret_sentinel, count=5000000)
    end_pc = emu_pc = uc.reg_read(A64.UC_ARM64_REG_PC)
    assert end_pc == ret_sentinel, f"AArch64 emu did not reach return sentinel: pc=0x{emu_pc:x}"

    res = bytes(files[RESULT_PATH]) if RESULT_PATH in files else None
    return res, cp_pages, dma_log


def get_init_array_span(so_bytes: bytes, loads: list) -> tuple[int, int]:
    e_phoff = struct.unpack_from("<Q", so_bytes, 32)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", so_bytes, 54)
    dyn_off = dyn_size = 0
    for i in range(e_phnum):
        p_type, _, p_off, _, _, p_filesz, _, _ = struct.unpack_from(
            "<IIQQQQQQ", so_bytes, e_phoff + i * e_phentsize
        )
        if p_type == 2:
            dyn_off, dyn_size = p_off, p_filesz
    dyn = {}
    for off in range(dyn_off, dyn_off + dyn_size, 16):
        tag, val = struct.unpack_from("<qQ", so_bytes, off)
        if tag == 0:
            break
        dyn[tag] = val
    return dyn[DT_INIT_ARRAY], dyn[DT_INIT_ARRAYSZ]


def init_array_entries(so_bytes: bytes, info: dict) -> list[int]:
    va, sz = get_init_array_span(so_bytes, info["loads"])
    for lv, lo, lfsz, _, _ in info["loads"]:
        if lv <= va < lv + lfsz:
            off = lo + (va - lv)
            return list(struct.unpack_from(f"<{sz // 8}Q", so_bytes, off))
    return []


def build_stock_pages(cp_bytes: bytes | None, design: dict) -> dict[int, bytearray]:
    pages: dict[int, bytearray] = {}
    needed_pages = {int(p["page"], 16) for p in design["patches"]} | {
        int(g["page"], 16) for g in design["guards"]
    }
    for paddr in needed_pages:
        if cp_bytes is not None:
            off = paddr - CP_BASE
            pages[paddr] = bytearray(cp_bytes[off : off + 4096])
        else:
            buf = bytearray(b"\xaa" * 4096)
            for p in design["patches"]:
                if int(p["page"], 16) == paddr:
                    o = int(p["ram_address"], 16) & 0xFFF
                    buf[o : o + 4] = bytes.fromhex(p["old"])
            for g in design["guards"]:
                if int(g["page"], 16) == paddr:
                    o = int(g["ram_address"], 16) & 0xFFF
                    gb = bytes.fromhex(g["bytes"])
                    buf[o : o + len(gb)] = gb
            pages[paddr] = buf
    return pages


def verify_a64_helpers(cp_bytes: bytes | None, design: dict) -> None:
    l41 = (HERE / "libJit_a6700_L41.so").read_bytes()
    l42 = (HERE / "libJit_a6700_L42.so").read_bytes()
    assert len(l41) <= 65520 and len(l42) <= 65520

    stock = build_stock_pages(cp_bytes, design)

    def clone(m):
        return {k: bytearray(v) for k, v in m.items()}

    # 1. Apply L41 on stock -> DONE, only the 4 sites mutated
    mem = clone(stock)
    res, mem, _ = run_a64_helper(l41, mem)
    c1 = check_readcheck_contract(res, 41)
    assert c1["outcome"] == "DONE" and not c1["problems"], c1
    changed_addrs = set()
    for paddr in stock:
        for i in range(4096):
            if mem[paddr][i] != stock[paddr][i]:
                changed_addrs.add(paddr + i)
    expected_mutated = set()
    for p in design["patches"]:
        ra = int(p["ram_address"], 16)
        old = bytes.fromhex(p["old"])
        new = bytes.fromhex(p["new"])
        for i in range(4):
            if old[i] != new[i]:
                expected_mutated.add(ra + i)
    assert changed_addrs == expected_mutated, f"unexpected mutations: {sorted(hex(x) for x in changed_addrs)}"
    patched_snapshot = clone(mem)

    # 2. Idempotent L41 re-run -> NOTHING TO DO
    res2, mem2, dlog2 = run_a64_helper(l41, clone(patched_snapshot))
    c2 = check_readcheck_contract(res2, 41)
    assert c2["outcome"] == "NOTHING TO DO" and mem2 == patched_snapshot
    assert all(d == 0 for d, *_ in dlog2), "idempotent apply must not DMA-write"

    # 3. Putback L42 -> DONE, restores stock byte-for-byte
    res3, mem3, _ = run_a64_helper(l42, clone(patched_snapshot))
    c3 = check_readcheck_contract(res3, 42)
    assert c3["outcome"] == "DONE" and mem3 == stock, c3

    # 4. Idempotent L42 on stock -> NOTHING TO DO
    res4, mem4, dlog4 = run_a64_helper(l42, clone(stock))
    c4 = check_readcheck_contract(res4, 42)
    assert c4["outcome"] == "NOTHING TO DO" and mem4 == stock
    assert all(d == 0 for d, *_ in dlog4)

    # 5. Stock sensor-window guard: L5 active (3876 rows = 0x0f24, row 214 = 0x00d6, reg 0x27)
    mem_l5 = clone(stock)
    mem_l5[0x00EB4000][0xD28 : 0xD2A] = b"\x24\x0f"
    mem_l5[0x00DC7000][0xC06 : 0xC08] = b"\xd6\x00"
    mem_l5[0x00EB5000][0x61A : 0x61C] = b"\xd6\x00"
    mem_l5[0x010CD000][0x675] = 0x27
    res5, mem5_after, dlog5 = run_a64_helper(l41, clone(mem_l5))
    c5 = check_readcheck_contract(res5, 41)
    assert c5["outcome"] == "NOT DONE" and "sensor-window guard refused" in c5["text"]
    assert mem5_after == mem_l5 and all(d == 0 for d, *_ in dlog5)

    # 6. Stock sensor-window guard: T5 / ogsq_a6700_200 active (3968 rows = 0x0f80, row 94 = 0x005e, reg 0xaf)
    mem_t5 = clone(stock)
    mem_t5[0x00EB4000][0xD28 : 0xD2A] = b"\x80\x0f"
    mem_t5[0x00DC7000][0xC06 : 0xC08] = b"\x5e\x00"
    mem_t5[0x00EB5000][0x61A : 0x61C] = b"\x5e\x00"
    mem_t5[0x010CD000][0x675] = 0xAF
    res6, mem6_after, dlog6 = run_a64_helper(l41, clone(mem_t5))
    c6 = check_readcheck_contract(res6, 41)
    assert c6["outcome"] == "NOT DONE" and "sensor-window guard refused" in c6["text"]
    assert mem6_after == mem_t5 and all(d == 0 for d, *_ in dlog6)

    # 7. Code-anchor guard mismatch -> NOT DONE, zero writes
    mem_ca = clone(stock)
    mem_ca[0x004B4000][0x638] ^= 0x01
    res7, mem7_after, dlog7 = run_a64_helper(l41, clone(mem_ca))
    c7 = check_readcheck_contract(res7, 41)
    assert c7["outcome"] == "NOT DONE" and "code anchor guard refused" in c7["text"]
    assert mem7_after == mem_ca and all(d == 0 for d, *_ in dlog7)

    # 8. Mixed/foreign bytes at site -> NOT DONE, zero writes
    mem_mix = clone(stock)
    mem_mix[0x004B4000][0x5C8] = 0x02  # half-patched
    res8, mem8_after, dlog8 = run_a64_helper(l41, clone(mem_mix))
    c8 = check_readcheck_contract(res8, 41)
    assert c8["outcome"] == "NOT DONE" and "global precheck refused" in c8["text"]
    assert mem8_after == mem_mix and all(d == 0 for d, *_ in dlog8)

    # 9. DMA write failure on second page write -> rollback restores first page
    writes_seen = 0

    def fail_second_write(seq, direction, src, dst, sz):
        nonlocal writes_seen
        if direction == 1:
            writes_seen += 1
            return writes_seen == 2
        return False

    res9, mem9, _ = run_a64_helper(l41, clone(stock), dma_fail_fn=fail_second_write)
    c9 = check_readcheck_contract(res9, 41)
    assert c9["outcome"] == "NOT DONE" and "original pages restored and verified" in c9["text"]
    assert mem9 == stock

    # 10. Silent/corrupted readback after write, with failing undo -> UNDO INCOMPLETE / battery pull
    write_count = 0

    def fail_undo_write(seq, direction, src, dst, sz):
        nonlocal write_count
        if direction == 1:
            write_count += 1
            return write_count >= 2  # undo write fails
        return False

    def corrupt_readback(seq, src, page_buf):
        if write_count == 1 and src == 0x004B4000:
            page_buf[0x5C8] ^= 0xFF

    res10, _, _ = run_a64_helper(
        l41, clone(stock), dma_fail_fn=fail_undo_write, read_corrupt_fn=corrupt_readback
    )
    c10 = check_readcheck_contract(res10, 41)
    assert c10["outcome"] == "UNDO INCOMPLETE" and "battery pull required" in c10["text"]

    # 11. O_EXCL existing result file -> no DMA calls, existing result untouched
    sentinel = b"already-present"
    res11, mem11, dlog11 = run_a64_helper(l41, clone(stock), existing_result=sentinel)
    assert res11 == sentinel and mem11 == stock and dlog11 == []

    print("[PASS] ARM64 Unicorn .so helper checks: 11/11 cases passed (L41 + L42, guards, rollback, O_EXCL)")


def verify_reproducible_builds() -> None:
    l41_shipped = (HERE / "libJit_a6700_L41.so").read_bytes()
    l42_shipped = (HERE / "libJit_a6700_L42.so").read_bytes()
    with tempfile.TemporaryDirectory() as td:
        b1 = Path(td) / "b1"
        b2 = Path(td) / "b2"
        env = dict(os.environ, ZIG_PY=sys.executable)
        subprocess.run(["sh", str(HERE / "build.sh"), str(b1)], check=True, env=env)
        subprocess.run(["sh", str(HERE / "build.sh"), str(b2)], check=True, env=env)
        b1_l41 = (b1 / "libJit_a6700_L41.so").read_bytes()
        b2_l41 = (b2 / "libJit_a6700_L41.so").read_bytes()
        b1_l42 = (b1 / "libJit_a6700_L42.so").read_bytes()
        b2_l42 = (b2 / "libJit_a6700_L42.so").read_bytes()
        assert b1_l41 == b2_l41 == l41_shipped, "L41 build not byte-identical!"
        assert b1_l42 == b2_l42 == l42_shipped, "L42 build not byte-identical!"
    print("[PASS] Reproducible build check: 2 isolated builds byte-identical to shipped L41/L42 .so files")


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline verifier for a6700 2.00 1080p oversampling")
    ap.add_argument("--cpapp", help="Path to a6700 2.00 cpapp-b.bin")
    ap.add_argument("--no-firmware", action="store_true", help="Skip cpapp-b.bin checks if firmware unavailable")
    args = ap.parse_args()

    design = json.loads((HERE / "fhd60_oversample_a6700_200.json").read_text(encoding="utf-8"))
    cp_path = None if args.no_firmware else find_cpapp(args.cpapp)
    cp_bytes = cp_path.read_bytes() if cp_path is not None else None

    if cp_bytes is not None:
        verify_firmware_and_design(cp_bytes, design)
        verify_thumb_emulation(cp_bytes, design)
    elif not args.no_firmware:
        raise SystemExit("cpapp-b.bin not found (pass --cpapp PATH or --no-firmware)")
    else:
        print("[SKIP] cpapp-b.bin checks skipped (--no-firmware)")

    verify_a64_helpers(cp_bytes, design)
    verify_reproducible_builds()
    print("[ALL PASS] a6700 2.00 1080p oversampling verification complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
