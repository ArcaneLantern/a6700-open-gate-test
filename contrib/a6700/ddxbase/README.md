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

## Paired `ddxcopy_a6700_v1` Shifter Routine

`ddxbase` apply (`D16`, `E16`, `Y16`, `Z16`) and putback (`Z17`, `Y17`, `E17`, `D17`) also install/remove the paired Thumb-2 `ddxcopy` shifter cave (`0xc12d80..0xc12ef4`, 93 words) and atomic hook (`0x8c3c64`: `bl 0x77a7e6` -> `bl 0xc12d80`, 5 unique 16B guards across `expected_words_ddxcopy_a6700_cave.h` and `expected_words_ddxcopy_a6700_main.h`).
- `Y16` (`libJit_a6700_ddxcopy16.so`, `LEVEL=1916`): writes the 93-word cave.
- `Z16` (`libJit_a6700_ddxcopyc16.so`, `LEVEL=2016`): commits `0x8c3c64`.
- `Z17` (`libJit_a6700_ddxcopyc17.so`, `LEVEL=2017`): restores `0x8c3c64` FIRST.
- `Y17` (`libJit_a6700_ddxcopy17.so`, `LEVEL=1917`): zeros the cave.
