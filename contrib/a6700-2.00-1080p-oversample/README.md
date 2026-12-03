# A6700 (ILCE-6700) 2.00 — 1080p 59.94p / 50p 6K Oversampling (L41 / L42)

Standalone **ILCE-6700 firmware 2.00** port of [`gudelgado1`](https://github.com/gudelgado1)'s 4-instruction 1080p 59.94p/50p 6K-oversampling patch (ported from [ArcaneLantern/fx30-open-gate-test#34](https://github.com/ArcaneLantern/fx30-open-gate-test/pull/34)).

Four Thumb-2 `MOV.W` instructions in `LiveGetMode` and `RecGetMode` redirect 1080p 59.94p (NTSC) / 50p (PAL) from drive mode `0x0B20` (Column 4, `1984x1116` 3x3 line-skipping) to the stock 4K60 drive mode `0x0820` (Column 1, `5952x3348` 6K 1:1 readout). The camera still encodes 1920x1080. Only volatile coprocessor RAM is patched; a cold boot / battery pull restores stock firmware.

## Verified Firmware Sites (`cpapp-b.bin`, load base `0x108000`)

Target binary: `cpapp-b.bin` (SHA-256 `61b7fe5c0ce227ea865d799b81fe77ae359b7c5dcd39d13c9c2241d9cad23559`).

| ID | Function | RAM Address | File Offset | Page | Stock (`0x0B20`) | Target (`0x0820`) |
|---|---|---:|---:|---:|---|---|
| A1 | `LiveGetMode` | `0x00b0d978` | `0xa05978` | `0x00b0d000` | `4ff43266` (`mov.w r6, #0xb20`) | `4ff40266` (`mov.w r6, #0x820`) |
| A2 | `LiveGetMode` | `0x00b0d97c` | `0xa0597c` | `0x00b0d000` | `4ff43261` (`mov.w r1, #0xb20`) | `4ff40261` (`mov.w r1, #0x820`) |
| A3 | `RecGetMode` | `0x004b45c6` | `0x3ac5c6` | `0x004b4000` | `4ff43266` (`mov.w r6, #0xb20`) | `4ff40266` (`mov.w r6, #0x820`) |
| A4 | `RecGetMode` | `0x004b45ca` | `0x3ac5ca` | `0x004b4000` | `4ff43261` (`mov.w r1, #0xb20`) | `4ff40261` (`mov.w r1, #0x820`) |

> **Note on alignment:** Unlike FX30 6.01, `RecGetMode` sites `0x004b45c6` and `0x004b45ca` are Thumb-2 halfword-aligned (`addr & 3 == 2`).
>
> **Note on fatal fallbacks:** `RecGetMode` (`0x004b4662`) and `LiveGetMode` (`0x00b0d9ac`) also contain `mov.w r6, #0xb20` after `bl 0x00b287b4` (`"FW: FATAL! Mode/GetImgMode.cpp"`), which is only reached if `0x0096ea8a` rejects the chosen mode. Because `0x0820` is already validated by `0x0096ea8a` on the 4K60 path immediately below (`0x004b4638`/`0x00b0d982`), those fatal-log fallbacks are intentionally left stock.

## Readout Timing & Stock Sensor-Window Guard

From A6700 `DriveModeArr` (`0x00dc7b5c`), `column_map` (`0x010ce250`), `stream0` (`0x00eb4cc2`), and stored drive-parameter records (72 MHz pixel/line clock):
- `0x0B20` (index `10`, Col `4`): `1984x1116`, `HMAX=440`, `VMAX=2730` (NTSC 59.94p) / `3270` (PAL 50p), active readout `6.820 ms`.
- `0x0820` (index `2`, Col `1`): `5952x3348`, `HMAX=340` (`4.722 us/line`), `VMAX=3528` / `VMAXh=1764` (NTSC 59.94p) / `VMAX=4230` / `VMAXh=2115` (PAL 50p), active readout `15.810 ms` — fits both `16.68 ms` (59.94p) and `20.0 ms` (50p).

**Incompatible with Open Gate `L5` / `T5`:** Open Gate `L5` (`ogsq_a6700_v1`, 3,876 rows -> ~`18.30 ms`) and `T5` / `ogsq_a6700_200` (3,968 rows -> ~`18.74 ms`) widen `0x0820` beyond the `16.68 ms` 59.94p frame budget. Therefore `L41` enforces read-only stock sensor-window guards before any CP write:
- `0x00dc7c06` (`crop[2]` start row `406` = `96 01`; `L5=214`, `T5=94`)
- `0x00eb4d28` (`stream0[2]` height `3348` = `14 0d`; `L5=3876`, `T5=3968`)
- `0x00eb561a` (`lc[2]` reg start row `406` = `96 01`; `L5=214`, `T5=94`)
- `0x010cd675` (`matrix` Col 1 `first_row` low byte `0xe7`; `L5=0x27`, `T5=0xaf`)

If any sensor guard or code-anchor guard mismatches, `L41` aborts with `NOT DONE` and performs zero CP writes. Both `L41` (apply) and `L42` (putback) verify full 4 KiB page readbacks with an inverted fill pattern and roll back touched pages on error, writing `/tmp_wbshd/readcheck_result.txt` in the `a6700-open-gate-test` contract.

## Files

- `fhd60_oversample_a6700_200.json` — Clean-room design JSON (sites, stock sensor-window guards, code-anchor guards).
- `expected_sites_1080pos_a6700_v1.h` — C site and guard table header.
- `src/a6700_1080pos.c` — Freestanding AArch64 helper source (no libc, `NEEDED libsencore.so`, `SONAME libJit.so`).
- `build.sh` — Reproducible build script (`python -m ziglang cc` / `zig cc`, `-nostdlib -ffreestanding`).
- `libJit_a6700_L41.so` — Compiled apply helper (`11,312` bytes).
- `libJit_a6700_L42.so` — Compiled putback helper (`10,240` bytes).
- `verify_oversample.py` — Offline Capstone + Unicorn ARM32 Thumb + Unicorn ARM64 + reproducibility verifier.

## Offline Verification & Reproducible Build

```sh
# Reproducible build (builds into a fresh output directory)
sh build.sh /tmp/a6700_os_rebuild
cmp libJit_a6700_L41.so /tmp/a6700_os_rebuild/libJit_a6700_L41.so
cmp libJit_a6700_L42.so /tmp/a6700_os_rebuild/libJit_a6700_L42.so

# Full offline verification (Capstone + Unicorn ARM32 Thumb + Unicorn ARM64 + 2-build repro)
python -B verify_oversample.py
```

**Hardware status:** Verified strictly offline via Capstone disassembly and Unicorn ARM32/ARM64 emulation on A6700 2.00 `cpapp-b.bin`; not yet run on physical A6700 hardware.

## License and Credits

GPL-3.0-only, matching the upstream `a6700-open-gate-test` repository.
Credits to **`gudelgado1`** for the original FX30 6.01 1080p 6K-oversampling discovery, helper architecture, and Stage 1 measurement methodology ([ArcaneLantern/fx30-open-gate-test#34](https://github.com/ArcaneLantern/fx30-open-gate-test/pull/34)), and to ArcaneLantern and contributors for `a6700-open-gate-test`.
