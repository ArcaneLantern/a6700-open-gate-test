# ddxbase_a6700_v1

**Status: OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.**

Dynamic DDX base patch (`ddxbase_a6700_v1`) for Sony A6700 (`ILCE-6700`, firmware `2.00`, `cpapp-b.bin`).

## Purpose

Stock `cpapp-b.bin` uses static descriptor tables indexed by drive mode when loading sensor DDX setups at `0x8c45e0`. `ddxbase_a6700_v1` redirects `0x8c45e0` into a small Thumb-2 code cave (`0xc12f40..0xc12fe8`) that inspects the loaded descriptor's `rect_h` and, for affected open-gate/high-height drive modes (`(mode & ~0x2010) in {0x0820, 0x0880, 0x08c0}` when `rect_h > 3348` and `rect_h != desc.rect_h`), routes the DDX base lookup dynamically so the camera does not load mismatched DDX base settings.

## Two-Step Apply / Putback

- `D16` (`libJit_a6700_ddx16.so`, `LEVEL=1716`): writes the 42-word Thumb-2 cave at `0xc12f40..0xc12fe8` (`< 0xc13000` executable code page end; `cpapp-b.bin` tail zeros `0xc12d68..0xc13000`).
- `E16` (`libJit_a6700_ddxc16.so`, `LEVEL=1816`): atomically redirects `0x8c45e0` (`2b46fff7` -> `4ef3aebc`, `b.w 0xc12f40`).
- `E17` (`libJit_a6700_ddxc17.so`, `LEVEL=1817`): restores `0x8c45e0` (`4ef3aebc` -> `2b46fff7`).
- `D17` (`libJit_a6700_ddx17.so`, `LEVEL=1717`): zeros the cave `0xc12f40..0xc12fe8`.

## Verification

- Offline Unicorn ARM32 Thumb-2 emulation (`emu_ddxbase.py`): 25/25 test cases passed, with strict `XN=0` code boundary (`< 0xc13000`) and `UC_PROT_READ`-only mapping on `.rodata >= 0xc13000`.
- Build & `.so` emulation (`build_ddxbase.py`): 31/31 checks passed (110/110 guard/site refusals, 8/8 readback rollbacks, 25/25 Thumb-2 cases).
- Physical hardware testing: **NOT YET RUN ON PHYSICAL HARDWARE**.
